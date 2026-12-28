# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Prüfung nur, was sich geändert hat (pruef_design.py): Zuordnung Seite -> Quellen, Merker der grünen Läufe, Verteilung auf die Teile,
Aufräumen (Übergaben der Teile, Protokoll der Prüf-Dienste, alte Wegwerf-Ordner im Temp-Ordner)."""
import contextlib
import datetime
import inspect
import io
import json
import math
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import warnings
from unittest import mock
from tests import vorlage  # noqa: E402

try:
    import pruef_design
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    pruef_design = None

MESSEN, KACHEL_MESSEN = "async function messen(", "async function kachelMessen("   # messen() vergleicht die Bilder in kachelMessen() je Kachel (09.12.2026)
ZUSTAENDE = {"start": "start", "urlaub": "urlaub", "urlaub-erweitert": "urlaub", "leiste-passt": "start"}


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class Zuordnung(unittest.TestCase):
    """Eine Änderung trifft nur die Seiten, deren Quellen sie berührt; CSS, Prüfwerkzeug und gemeinsame Teile treffen alle."""

    def setUp(self):
        """Legt ein Mini-Projekt mit den Dateien an, aus denen die Design-Prüfung ihre Summen bildet."""
        self.basis = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.basis, True)
        for name, text in {"app/web/grundlage.css": "body{}", "app/web/index.html": "<html>",
                           "doku/design_pruefung.js": "x", "pruef_design.py": "p", "werkzeuge/pruefen/pruef_design.mjs": "m",
                           "doku/design/referenz/web-1280-dunkel--urlaub-erweitert.jpg": "u", "doku/design/referenz/web-1280-dunkel--leiste-passt.jpg": "l"}.items():
            self.schreiben(name, text)

    def schreiben(self, name, text):
        """Schreibt eine Datei ins Mini-Projekt und legt fehlende Ordner an."""
        pfad = os.path.join(self.basis, name)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)

    def geaendert(self):
        """Merkt die Seitensummen und liefert eine Funktion, die die seither geänderten Seiten nennt."""
        vorher = pruef_design.seiten_summen(ZUSTAENDE, self.basis)
        return lambda: sorted(s for s, w in pruef_design.seiten_summen(ZUSTAENDE, self.basis).items() if vorher[s] != w)

    def test_anmeldedienst_trifft_nur_seine_seite(self):
        """CSS und Python des Anmeldedienstes ändern nur die Prüf-Seite „anmeldedienst“ (gemeinsam, wenn es keinen Zustand dafür gibt); Doku daneben zählt nicht."""
        zustaende = {**ZUSTAENDE, "anmeldedienst-anmelden": "anmeldedienst"}
        for datei in ("anmeldedienst.css", "anmeldedienst.py"):
            vorher = pruef_design.seiten_summen(zustaende, self.basis)
            self.schreiben("anmeldedienst/" + datei, "neu " + datei)
            nachher = pruef_design.seiten_summen(zustaende, self.basis)
            self.assertEqual(sorted(s for s in nachher if nachher[s] != vorher[s]), ["anmeldedienst"], datei)
        vorher = pruef_design.seiten_summen(zustaende, self.basis)
        self.schreiben("anmeldedienst/README.md", "Doku")
        self.assertEqual(pruef_design.seiten_summen(zustaende, self.basis), vorher)
        vorher = pruef_design.seiten_summen(ZUSTAENDE, self.basis)
        self.schreiben("anmeldedienst/anmeldedienst.css", "noch neuer")
        self.assertTrue(all(pruef_design.seiten_summen(ZUSTAENDE, self.basis)[s] != vorher[s] for s in vorher))   # ohne Prüf-Seite: gemeinsam, alle ändern sich

    def test_css_html_und_werkzeug_treffen_alle(self):
        """Grundlage, bausteine/, CSS, HTML, Prüfwerkzeug und Messskript treffen alle Seiten."""
        for name in ("app/web/grundlage.js", "app/web/bausteine/blatt.js", "app/web/grundlage.css", "app/web/index.html", "werkzeuge/pruefen/pruef_design.mjs",
                     "doku/design_pruefung.js"):
            nachher = self.geaendert()
            self.schreiben(name, "neu")
            self.assertEqual(nachher(), ["start", "urlaub"], name)

    def test_referenzbild_trifft_seine_seite(self):
        """Ein geändertes Referenzbild trifft nur die Seite seines Zustands."""
        nachher = self.geaendert()
        self.schreiben("doku/design/referenz/web-1280-dunkel--urlaub-erweitert.jpg", "neu")
        self.assertEqual(nachher(), ["urlaub"])
        nachher = self.geaendert()
        self.schreiben("doku/design/referenz/web-1280-dunkel--leiste-passt.jpg", "neu")   # Zustand der Seite start ohne Seitennamen im Bild
        self.assertEqual(nachher(), ["start"])

    def test_wiki_ausschnitt_trifft_seine_seite(self):
        """Ein Wiki-Ausschnitt (<Kombination>--<Zustand>--wiki[-Teil].jpg) gehört zur Seite seines Zustands, nicht zu allen."""
        for datei in ("web-1280-dunkel--urlaub-erweitert--wiki.jpg", "web-1280-dunkel--urlaub-erweitert--wiki-karte.jpg"):
            nachher = self.geaendert()
            self.schreiben("doku/design/referenz/" + datei, "neu")
            self.assertEqual(nachher(), ["urlaub"], datei)

    def test_versionsnummer_aendert_nichts(self):
        """Eine neue Versionsnummer allein ändert keine Seite."""
        nachher = self.geaendert()
        self.schreiben("app/web/index.html", "<html>20261118.1825")
        self.assertEqual(nachher(), [])

    def test_python_trifft_alle(self):
        """app/*.py liefert Bildinhalte (Meldungen, Demo-Tage, Zahlen): jede Python-Datei zählt für alle Seiten."""
        self.schreiben("app/server.py", "a")
        nachher = self.geaendert()
        self.schreiben("app/server.py", "b")
        self.assertEqual(nachher(), ["start", "urlaub"])

    def test_python_in_unterordnern_trifft_alle(self):
        """Auch Python in Unterordnern von app (Routen, Daten mit der Demo, Rechenkern, Ausgabe) liefert Bildinhalte: trifft alle Seiten und den Stand
        für vor_dem_bau; __pycache__ zählt nicht."""
        for name in ("app/routen/routen_urlaub.py", "app/daten/demo.py", "app/kern/regeln.py", "app/ausgabe/export.py"):
            self.schreiben(name, "a")
            nachher = self.geaendert()
            with mock.patch.object(pruef_design, "HIER", self.basis), mock.patch.object(pruef_design, "WERKZEUG", ()):
                stand = pruef_design._stand()
                self.schreiben(name, "b")
                self.assertNotEqual(pruef_design._stand(), stand, name)
            self.assertEqual(nachher(), ["start", "urlaub"], name)
        nachher = self.geaendert()
        self.schreiben("app/kern/__pycache__/regeln.cpython-315.pyc", "x")
        self.assertEqual(nachher(), [])

    def test_seiten_ordner_nur_ihre_seite(self):
        """app/web/seiten/<x>.js und .css treffen nur die Seite x, auch Teil-Dateien (Stamm vor dem ersten „_“)."""
        for name in ("seiten/urlaub.js", "seiten/urlaub.css", "seiten/urlaub_planung.js"):
            self.schreiben("app/web/" + name, "a")
            nachher = self.geaendert()
            self.schreiben("app/web/" + name, "b")
            self.assertEqual(nachher(), ["urlaub"], name)

    def test_grundlage_bausteine_und_zustaende_treffen_alle(self):
        """Grundlage, Bausteine, Anlauf, eine Seiten-Datei ohne Zustand und die Zustands-Dateien der Prüfung treffen alle Seiten."""
        for name in ("app/web/grundlage.js", "app/web/bausteine/blatt.js", "app/web/bausteine/blatt.css", "app/web/anlauf.js",
                     "app/web/seiten/mehr.js", "werkzeuge/pruefen/zustaende/gemeinsam.mjs", "werkzeuge/pruefen/zustaende/urlaub.mjs"):
            self.schreiben(name, "a")
            nachher = self.geaendert()
            self.schreiben(name, "b")
            self.assertEqual(nachher(), ["start", "urlaub"], name)

    def test_seite_der_datei(self):
        """Seite einer Datei unter app/web (Pfad relativ, mit /); None: gilt für alle Seiten."""
        for pfad, seite in (("seiten/start.js", "start"), ("seiten/einstellungen_profile.css", "einstellungen"), ("seiten/hilfe.js", "hilfe"),
                            ("seiten/sync.js", "sync"), ("seiten/sync_github.js", "sync"), ("hilfe.js", None),
                            ("seiten/_start.js", None), ("seiten/start.js.bak", None), ("seiten/start.html", None), ("seiten/unter/start.js", None),
                            ("bausteine/start.js", None), ("start.js", None), ("grundlage.css", None), ("xseiten/start.js", None)):
            self.assertEqual(pruef_design.seite_der_datei(pfad), seite, pfad)


WAECHTER_WEB = {
    "index.html": '<script src="grundlage.js"></script>\n<script src="bausteine/blatt.js"></script>\n<script src="seiten/start.js"></script>\n'
                  '<script src="seiten/urlaub.js"></script>\n<script src="seiten/hilfe.js"></script>\n'
                  '<script src="anlauf.js"></script>\n',
    "grundlage.js": '"use strict";\n// Urheberhinweis\nconst SEITEN = {start: seiteStart, urlaub: seiteUrlaub, hilfe: seiteHilfe};\nconst AKTIONEN = {urlaubAnsicht};\n'
                    'function hilfe() { return 2; }\nasync function zeigen() {\n  // zeichnet nie urlaubAnsicht selbst\n  return SEITEN[name]();\n}\n',
    "bausteine/blatt.js": '"use strict";\nfunction blatt() { return hilfe(); }\n',
    "seiten/start.js": '"use strict";\nfunction seiteStart() { return blatt(); }\n',
    "seiten/urlaub.js": '"use strict";\nfunction seiteUrlaub() { return `<button data-klick="urlaubAnsicht">` + hilfe(); }\nfunction urlaubAnsicht() { return 1; }\n',
    "seiten/hilfe.js": '"use strict";\nfunction seiteHilfe() { return "Hilfe"; }\n',
    "anlauf.js": '"use strict";\ndocument.addEventListener("click", ev => AKTIONEN[ev.target.dataset.klick]());\nzeigen();\n',
}


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class Waechter(unittest.TestCase):
    """seiten_verstoesse: Die Regel „seiten/<x>.js gehört nur zur Seite x“ stimmt nur, wenn weder eine andere Seite noch die Grundlage einen Namen
    aus einer Seiten-Datei erreicht und keine Seiten-Datei beim Laden etwas ausführt (sonst prüft --geaendert zu wenig)."""

    def setUp(self):
        """Legt einen Web-Ordner mit den Dateien aus WAECHTER_WEB an."""
        self.web = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.web, True)
        for name, text in WAECHTER_WEB.items():
            self.schreiben(name, text)

    def schreiben(self, name, text):
        """Legt eine Datei im Prüf-Ordner app/web an."""
        _schreiben(os.path.join(self.web, name), text)

    def ersetzen(self, name, alt, neu):
        """Schreibt die Datei name aus WAECHTER_WEB mit einer Ersetzung."""
        self.assertIn(alt, WAECHTER_WEB[name])
        self.schreiben(name, WAECHTER_WEB[name].replace(alt, neu))

    def test_sauberer_schnitt(self):
        """Seiten, Grundlage, Baustein und Hilfe wie vorgesehen: kein Verstoß. Ein Kommentar der Grundlage mit dem Namen einer Seitenfunktion sind kein Aufruf."""
        self.assertEqual(pruef_design.seiten_verstoesse(self.web), [])

    def test_seite_nutzt_andere_seite(self):
        """Ein Name, den zwei Seiten brauchen, gehört in die Grundlage oder einen Baustein."""
        self.ersetzen("seiten/start.js", "return blatt();", "return blatt() + urlaubAnsicht();")
        self.assertEqual(pruef_design.seiten_verstoesse(self.web), ["seiten/urlaub.js: urlaubAnsicht wird auch von der Seite start erreicht"])

    def test_anweisung_beim_laden(self):
        """Code, der beim Laden einer Seiten-Datei läuft, wirkt auf alle Seiten."""
        self.ersetzen("seiten/urlaub.js", "function urlaubAnsicht", 'document.title = "x";\nfunction urlaubAnsicht')
        fehler = pruef_design.seiten_verstoesse(self.web)
        self.assertEqual(len(fehler), 1, fehler)
        self.assertIn("seiten/urlaub.js: Anweisung beim Laden", fehler[0])

    def test_grundlage_erreicht_seite(self):
        """Ruft die Grundlage einen Namen einer Seite direkt auf (nicht über SEITEN, AKTIONEN, WECHSEL), wirkt die Seiten-Datei auf alle Seiten."""
        self.ersetzen("grundlage.js", "return SEITEN[name]();", "return SEITEN[name]() + urlaubAnsicht();")
        self.assertEqual(pruef_design.seiten_verstoesse(self.web), ["seiten/urlaub.js: urlaubAnsicht wird von der Grundlage oder vom Start erreicht"])

    def test_verteiler_nennt_nur_namen(self):
        """WECHSEL und OHNE_SPERRE sind Tabellen des Verteilers wie AKTIONEN: Sie nennen Knöpfe beim Namen und rufen nichts auf."""
        self.ersetzen("anlauf.js", "zeigen();\n", 'const WECHSEL = {urlaubAnsicht};\nconst OHNE_SPERRE = ["urlaubAnsicht"];\ndocument.addEventListener("change", '
                      'ev => OHNE_SPERRE.includes(ev.target.dataset.wechsel) || WECHSEL[ev.target.dataset.wechsel]());\nzeigen();\n')
        self.assertEqual(pruef_design.seiten_verstoesse(self.web), [])

    def test_block_zeichnet_nur_im_behaelter_seiner_seite(self):
        """Ein Block, der zuerst seinen Behälter sucht und ohne ihn zurückkehrt, wirkt nur auf der Seite, die den Behälter zeichnet: Was er nennt,
        erreichen weder die Grundlage noch eine andere Seite über ihn. Zeichnet eine zweite Seite oder index.html den Behälter, oder läuft vor der
        Suche schon etwas, ist er ein Block wie jeder andere."""
        karte = ('async function urlaubKarte() {\n  const box = $("#urlaub-karte"); if (!box) return;\n'
                 '  box.innerHTML = `<button data-klick="urlaubAnsicht">`;\n}\nfunction merken() { urlaubKarte(); }\n')
        verstoss = ["seiten/urlaub.js: urlaubAnsicht wird von der Grundlage oder vom Start erreicht"]
        behaelter = '`<div id="urlaub-karte"></div>`'
        faelle = (("nur die Seite zeichnet den Behälter", {}, []),
                  ("zweite Seite zeichnet den Behälter", {"seiten/start.js": f"return blatt() + urlaubKarte() + {behaelter};"}, verstoss),
                  ("index.html zeichnet den Behälter", {"index.html": WAECHTER_WEB["index.html"] + '<div id="urlaub-karte"></div>\n'}, verstoss),
                  ("erst etwas tun, dann suchen", {"grundlage.js": karte.replace("  const box", "  merken.zahl = 1;\n  const box")}, verstoss))
        for fall, anders, erwartet in faelle:
            with self.subTest(fall=fall):
                self.schreiben("index.html", anders.get("index.html", WAECHTER_WEB["index.html"]))
                self.schreiben("grundlage.js", WAECHTER_WEB["grundlage.js"] + anders.get("grundlage.js", karte))
                self.ersetzen("anlauf.js", "zeigen();\n", "zeigen();\nmerken();\n")
                self.ersetzen("seiten/start.js", "return blatt();", anders.get("seiten/start.js", "return blatt() + urlaubKarte();"))
                self.ersetzen("seiten/urlaub.js", "return `<button", "return `<div id=\"urlaub-karte\"></div>` + urlaubKarte() + `<button")
                self.assertEqual(pruef_design.seiten_verstoesse(self.web), erwartet)

    def test_name_der_auch_ein_wort_ist(self):
        """Ein Name aus AUCH_WORT zählt als Schlüssel und als Wort im Text nicht; als Aufruf und als Name eines Knopfs zählt er weiter."""
        verstoss = ["seiten/urlaub.js: urlaubAnsicht wird von der Grundlage oder vom Start erreicht"]
        with mock.patch.dict(pruef_design.AUCH_WORT, {"urlaubAnsicht": "nur für diesen Test"}):
            self.ersetzen("grundlage.js", "return SEITEN[name]();", 'return SEITEN[name]() + {urlaubAnsicht: "die urlaubAnsicht im Text"}.urlaubAnsicht;')
            self.assertEqual(pruef_design.seiten_verstoesse(self.web), [])
            for bezug in ("urlaubAnsicht()", '`<a ${kl("urlaubAnsicht")}>`', '`<a data-klick="urlaubAnsicht">`', '`<i data-wechsel="urlaubAnsicht">`'):
                self.ersetzen("grundlage.js", "return SEITEN[name]();", f"return SEITEN[name]() + {bezug};")
                self.assertEqual(pruef_design.seiten_verstoesse(self.web), verstoss, bezug)

    def test_seiten_datei_fehlt_in_index(self):
        """Eine Seiten-Datei, die index.html nicht lädt, prüft der Wächter sonst gar nicht."""
        self.schreiben("seiten/krank.js", '"use strict";\nfunction seiteKrank() { return 1; }\n')
        self.assertEqual(pruef_design.seiten_verstoesse(self.web), ["seiten/krank.js: steht nicht in index.html"])

    def test_kommentar_ist_kein_aufruf(self):
        """Ein Funktionsname im Kommentar ist kein Aufruf (sonst machte ein Kommentar eine Seite zur Grundlage); eine Adresse mit // bleibt Code."""
        self.ersetzen("grundlage.js", "// zeichnet nie urlaubAnsicht selbst", "// zeichnet nie urlaubAnsicht(), auch nicht über seiteUrlaub")
        self.assertEqual(pruef_design.seiten_verstoesse(self.web), [])
        self.ersetzen("grundlage.js", "return SEITEN[name]();", 'return SEITEN[name]("https://x.example/") + urlaubAnsicht();')
        self.assertEqual(pruef_design.seiten_verstoesse(self.web), ["seiten/urlaub.js: urlaubAnsicht wird von der Grundlage oder vom Start erreicht"])


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class EchteDateien(unittest.TestCase):
    """Zuordnung und Wächter gegen die echten Dateien."""

    def test_seiten_summen(self):
        """seiten_summen läuft mit dem echten app/web."""
        self.assertEqual(sorted(pruef_design.seiten_summen({"start": "start", "hilfe": "hilfe"})), ["hilfe", "start"])

    def test_seiten_verstoesse(self):
        """Der echte Schnitt hält die Regel ein."""
        self.assertEqual(pruef_design.seiten_verstoesse(os.path.join(pruef_design.HIER, "app", "web")), [])

    def test_seite_von_aussen_wartet_auf_den_stil(self):
        """seiteErsetzen (Seiten des Anmeldedienstes nach einer Anfrage von außen) misst erst, wenn das Stylesheet geladen ist: sonst maß die
        Prüfung ab und zu die Seite ohne Stil (Kontrast 1.00, Felder 21 px hoch) und flackerte (N15, 13.12.2026)."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge", "pruefen", "pruef_design.mjs"), encoding="utf-8") as f:
            text = f.read()
        rumpf = re.search(r"async function seiteErsetzen\(k, html\) \{(.*?)\n\}", text, re.S).group(1)
        self.assertIn("link[rel=stylesheet]", rumpf)
        self.assertIn(".sheet", rumpf)

    def test_jede_ausnahme_noch_noetig(self):
        """Jeder Name in AUCH_WORT steht wirklich noch als Wort außerhalb seiner Seite: Ohne den Eintrag meldet der Wächter ihn (sonst Eintrag löschen)."""
        for name in pruef_design.AUCH_WORT:
            with mock.patch.dict(pruef_design.AUCH_WORT), self.subTest(name=name):
                del pruef_design.AUCH_WORT[name]
                fehler = pruef_design.seiten_verstoesse(os.path.join(pruef_design.HIER, "app", "web"))
                self.assertTrue(any(f": {name} wird " in zeile for zeile in fehler), fehler)


GEZIELT_ALLE = {"start": "start", "leer/start": "start", "urlaub": "urlaub", "urlaub/erweitert": "urlaub", "hilfe": "hilfe", "sicherung": "sicherung",
                "einstellungen": "einstellungen"}
GEZIELT_MJS = ('import {X} from "./gemeinsam.mjs";\nconst HILFE = "x";\n\nexport const DEMO = [\n  // Kommentar\n'
               '  ["urlaub", "urlaub", `eins`],\n  ["urlaub/erweitert", "urlaub", `zwei\n    weiter`],\n];\n')


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class Gezielt(unittest.TestCase):
    """--geaendert: Welche Zustände eine geänderte Datei trifft und in welcher Matrix (Text: nur TEXT_STICHPROBE, sonst alle Kombinationen)."""

    def treffer(self, pfad, alt, neu, web=None):
        """zustaende_der_datei mit der Mini-Oberfläche WAECHTER_WEB (Seiten start, urlaub, hilfe; web ersetzt einzelne Dateien)."""
        texte = {**{k: v for k, v in WAECHTER_WEB.items() if k.endswith(".js")}, **(web or {})}
        return pruef_design.zustaende_der_datei(pfad, alt, neu, GEZIELT_ALLE, (texte, WAECHTER_WEB["index.html"]))

    def test_tabelle(self):
        """Tabelle Datei -> (Zustände oder None = alle, Risiko). Seiten-Datei: ihre Zustände; Baustein: die Seiten, die ihn nutzen;
        Block der Grundlage: die Seiten, die ihn erreichen; Start der App, Anlauf, CSS der Grundlage, Python ohne Zuordnung: alle;
        Doku, Tests, Versionsnummer: keine."""
        start, urlaub, T, L = {"start", "leer/start"}, {"urlaub", "urlaub/erweitert"}, pruef_design.RISIKO_TEXT, pruef_design.RISIKO_LAYOUT
        blatt_neu = '"use strict";\nfunction blatt() { return hilfe() + 1; }\n'
        hilfe_alt = '"use strict";\nfunction seiteHilfe() { return "<b>Hilfe</b> zu allem"; }\n'
        faelle = (
            ("app/web/seiten/urlaub.js", WAECHTER_WEB["seiten/urlaub.js"], WAECHTER_WEB["seiten/urlaub.js"] + "function neu() {}\n", {}, urlaub, L),
            ("app/web/seiten/urlaub.css", ".a{}", ".a{gap:1px}", {}, urlaub, L),
            ("app/web/seiten/hilfe.js", hilfe_alt, hilfe_alt.replace("zu allem", "für alle"), {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", hilfe_alt, hilfe_alt.replace("<b>", "<b class='x'>"), {}, {"hilfe"}, L),
            ("app/web/seiten/hilfe.js", hilfe_alt, hilfe_alt.replace("return", "return 1 +"), {}, {"hilfe"}, L),
            ("app/web/seiten/hilfe.js", hilfe_alt, hilfe_alt.replace("<b>Hilfe", "<b>Hilfe und Rat"), {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", 'el.className = "rot";', 'el.className = "warn";', {}, {"hilfe"}, L),     # Klasse: Zeichenkette ohne Tag
            ("app/web/seiten/hilfe.js", 'const b = $("#box");', 'const b = $("#kasten");', {}, {"hilfe"}, L),     # Selektor
            ("app/web/seiten/hilfe.js", "x = `<ul>${liste.map(x => `<li>${x}</li>`).join(\"\")}</ul>`;",
             "x = `<ul>${liste.filter(f).map(x => `<li>${x}</li>`).join(\"\")}</ul>`;", {}, {"hilfe"}, L),       # Code in geschachtelter Vorlage
            ("app/web/seiten/hilfe.js", "x = `<p>${f({a: 1}, 2)}</p>`;", "x = `<p>${f({a: 1}, 3)}</p>`;", {}, {"hilfe"}, L),
            ("app/web/seiten/hilfe.js", "x = `<p>Alt ${n} Tage</p>`;", "x = `<p>Neu ${n} Tage</p>`;", {}, {"hilfe"}, T),
            # Text hinter einer geschachtelten Vorlage, einem Kommentar mit Apostroph oder einem regulären Ausdruck mit Anführungszeichen (echter Lauf
            # 25.11.2026: hilfe.js zählte eine Textänderung als Layout, weil die Zeichenketten davor falsch zerlegt waren)
            ("app/web/seiten/hilfe.js", "x = `<ul>${l.map(x => `<li>${x}</li>`).join(\"\")}</ul>`;\ny = `<p>Alt</p>`;",
             "x = `<ul>${l.map(x => `<li>${x}</li>`).join(\"\")}</ul>`;\ny = `<p>Neu und länger</p>`;", {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", "x = `<ul>${l.map(x => `<li>${x}</li>`).join(\"\")}</ul><p>Alt</p>`;",
             "x = `<ul>${l.map(x => `<li>${x}</li>`).join(\"\")}</ul><p>Neu</p>`;", {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", "// it's `x\nx = \"<b>Alt</b>\";", "// it's `x\nx = \"<b>Neu</b>\";", {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", "const r = /[\"'`]/g;\nx = \"<b>Alt</b>\";", "const r = /[\"'`]/g;\nx = \"<b>Neu</b>\";", {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", "const r = /[\"'`]/g;\nx = \"<b>Alt</b>\";", "const r = /[\"'`]/;\nx = \"<b>Alt</b>\";", {}, {"hilfe"}, L),
            ("app/web/seiten/hilfe.js", "a = b / 2; c = '<b>Alt</b>';", "a = b / 2; c = '<b>Neu</b>';", {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", "w = s.replace(/`/g, \"\");\nx = `<b>Alt</b>`;", "w = s.replace(/`/g, \"\");\nx = `<b>Neu</b>`;", {}, {"hilfe"}, T),
            ("app/web/seiten/hilfe.js", "w = s.replace(/`/g, \"\");\nx = `<b>Alt</b>`;", "w = s.replace(/`/, \"\");\nx = `<b>Alt</b>`;", {}, {"hilfe"}, L),
            ("app/web/seiten/hilfe.js", "x = `<b>Alt</b>`; // don't `\n", "x = `<b>Neu</b>`; // don't `\n", {}, {"hilfe"}, T),
            ("app/web/bausteine/blatt.js", WAECHTER_WEB["bausteine/blatt.js"], blatt_neu, {"bausteine/blatt.js": blatt_neu}, start, L),
            ("app/web/bausteine/blatt.js", WAECHTER_WEB["bausteine/blatt.js"], WAECHTER_WEB["bausteine/blatt.js"] + "// nur Kommentar\n", {}, set(), L),
            ("app/web/bausteine/blatt.css", ".b{}", ".b{gap:1px}", {}, start, L),
            ("app/web/bausteine/neu.js", None, "function neu() {}\n", {}, None, L),          # nicht in index.html
            ("app/web/grundlage.js", WAECHTER_WEB["grundlage.js"], WAECHTER_WEB["grundlage.js"].replace("return 2", "return 3"), {}, start | urlaub, L),
            ("app/web/grundlage.js", WAECHTER_WEB["grundlage.js"], WAECHTER_WEB["grundlage.js"].replace("return SEITEN", "return 1 && SEITEN"), {}, None, L),
            ("app/web/anlauf.js", WAECHTER_WEB["anlauf.js"], WAECHTER_WEB["anlauf.js"] + "zeigen();\n", {}, None, L),
            ("app/web/grundlage.css", "body{}", "body{gap:1px}", {}, None, L),
            ("app/web/lizenzen/a.txt", "a", "b", {}, None, T),
            ("werkzeuge/pruefen/zustaende/urlaub.mjs", GEZIELT_MJS, GEZIELT_MJS.replace("zwei", "drei"), {}, {"urlaub/erweitert"}, L),
            ("werkzeuge/pruefen/zustaende/urlaub.mjs", GEZIELT_MJS, GEZIELT_MJS.replace("Kommentar", "anders"), {}, set(), L),
            ("werkzeuge/pruefen/zustaende/urlaub.mjs", GEZIELT_MJS, GEZIELT_MJS.replace('"x"', '"y"'), {}, urlaub, L),   # außerhalb der Einträge
            ("werkzeuge/pruefen/zustaende/urlaub.mjs", None, GEZIELT_MJS, {}, urlaub, L),                                  # neu
            ("werkzeuge/pruefen/zustaende/gemeinsam.mjs", "a", "b", {}, None, L),
            ("doku/design/referenz/handy-375-dunkel--urlaub-erweitert.txt", "a", "b", {}, {"urlaub/erweitert"}, T),
            ("doku/design/referenz/web-768-hell--urlaub-erweitert.txt", "a", "b", {}, {"urlaub/erweitert"}, L),       # nicht in der Stichprobe
            ("doku/design/referenz/web-1280-hell--leer-start.jpg", "a", "b", {}, {"leer/start"}, L),
            ("doku/design/referenz/web-1280-hell--unbekannt.jpg", "a", "b", {}, None, L),
            ("app/routen/routen_sicherung.py", "a", "b", {}, {"sicherung", "einstellungen"}, L),
            ("app/kern/regeln.py", "a", "b", {}, None, L),
            ("app/urheber.py", "a", "b", {}, set(), T),
            ("README.md", "a", "b", {}, set(), T),
            ("tests/test_x.py", "a", "b", {}, set(), L),
        )
        for pfad, alt, neu, web, zustaende, risiko in faelle:
            with self.subTest(pfad=pfad, neu=neu[-30:]):
                gefunden, art, grund = self.treffer(pfad, alt, neu, web)
                self.assertEqual(gefunden, zustaende)
                if zustaende != set():
                    self.assertEqual(art, risiko)
                self.assertTrue(grund)

    def test_nur_text_ohne_warnung(self):
        """nur_text gibt keine Warnung aus (os.path.commonprefix ist ab Python 3.15 veraltet und stand mitten in der Ausgabe des Laufs)."""
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertTrue(pruef_design.nur_text('x = "<b>Alt</b>";', 'x = "<b>Neu</b>";'))

    def test_argumente(self):
        """Treffer -> Argumente an pruef_design.mjs und Zahl der Zustände: nur Text -> TEXT_STICHPROBE (--voll -, --stichprobe); einzelne
        Zustände -> --nur mit den echten Namen; alle mit Layout -> keine Einschränkung; nichts -> None."""
        T, L = pruef_design.RISIKO_TEXT, pruef_design.RISIKO_LAYOUT
        argumente = pruef_design.gezielte_argumente
        text = [pruef_design.STICHPROBE_SCHALTER, ",".join(pruef_design.TEXT_STICHPROBE)]
        self.assertIsNone(argumente([(set(), L)], GEZIELT_ALLE))
        self.assertEqual(argumente([({"hilfe"}, T)], GEZIELT_ALLE), (["--seiten", "hilfe", "--voll", "-"] + text, 1))
        self.assertEqual(argumente([({"hilfe"}, T), ({"urlaub", "urlaub/erweitert"}, L)], GEZIELT_ALLE),
                         (["--seiten", "hilfe,urlaub", "--voll", "urlaub"] + text, 3))
        self.assertEqual(argumente([({"urlaub", "urlaub/erweitert"}, L)], GEZIELT_ALLE), (["--seiten", "urlaub"], 2))
        self.assertEqual(argumente([(None, L), ({"hilfe"}, T)], GEZIELT_ALLE), ([], len(GEZIELT_ALLE)))
        self.assertEqual(argumente([(None, T)], GEZIELT_ALLE), (["--voll", "-"] + text, len(GEZIELT_ALLE)))
        neu, zahl = argumente([({"urlaub/erweitert"}, L), ({"start", "leer/start"}, T)], GEZIELT_ALLE)
        self.assertEqual((neu[:3], neu[-4:], zahl), (["--seiten", "start,urlaub", "--nur"], ["--voll", "urlaub"] + text, 3))
        nur = re.compile(neu[3])                                     # pruef_design.mjs prüft "<Kombination> <Zustand>"
        for name in ("web-1280-hell urlaub/erweitert", "handy-375-dunkel start", "web-768-hell leer/start"):
            self.assertTrue(nur.search(name), name)
        for name in ("web-1280-hell urlaub", "web-1280-hell leer/start-weiter", "web-1280-hell hilfe"):
            self.assertFalse(nur.search(name), name)

    def test_python_zuordnung_echt(self):
        """Jede Python-Datei in PYTHON_SEITEN gibt es, und jede genannte Seite hat Zustände (werkzeuge/pruefen/zustaende/<Seite>.mjs)."""
        hier = os.path.dirname(pruef_design.__file__)
        for pfad, seiten in pruef_design.PYTHON_SEITEN.items():
            self.assertTrue(os.path.isfile(os.path.join(hier, pfad)), pfad)
            for seite in seiten:
                self.assertTrue(os.path.isfile(os.path.join(hier, pruef_design.ZUSTAENDE_ORDNER, seite + ".mjs")), seite)

    def test_schalter_mit_und_ohne_bezug(self):
        """--geaendert ohne Wert (letzter Release-Tag) und mit Zweig oder Commit; nicht mit einer eigenen Auswahl (--seiten, --nur)."""
        for argumente in (["--geaendert"], ["--geaendert", "main"], ["--geaendert", "--schnell"]):
            self.assertEqual(pruef_design.optionen_fehler(argumente), "", argumente)
        for argumente in (["--geaendert", "--seiten", "start"], ["--geaendert", "--nur", "x"]):
            self.assertIn("wählt selbst aus", pruef_design.auswahl_fehler(argumente), argumente)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class Merker(unittest.TestCase):
    """build/design-geprueft.json: grüne Seiten und der volle grüne Stand; nie bei Befund oder bei Änderung während des Laufs."""

    def setUp(self):
        """Legt einen Temp-Ordner für den Merker an und entfernt DESIGN_PRUEFUNG aus der Umgebung."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        self.merker = os.path.join(ordner, "build", "design-geprueft.json")
        umgebung = mock.patch.dict(os.environ)                # DESIGN_PRUEFUNG=aus aus dem Release-Lauf darf vor_dem_bau hier nicht abschalten
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("DESIGN_PRUEFUNG", None)

    def test_nicht_merken_bei_befund_oder_aenderung(self):
        """Bei Befund nichts merken; eine Seite, die sich während des Laufs geändert hat, nicht, und dann auch keinen vollen Stand."""
        pruef_design.ergebnis_merken({"start": "a"}, {"start": "a"}, 1, ["start"], "s", self.merker)
        self.assertFalse(os.path.exists(self.merker))
        pruef_design.ergebnis_merken({"start": "a", "urlaub": "b"}, {"start": "a", "urlaub": "x"}, 0, ["start", "urlaub"], "s", self.merker)
        with open(self.merker, encoding="utf-8") as f:
            daten = json.load(f)
        self.assertEqual(daten["seiten"], {"start": "a"})          # urlaub hat sich während des Laufs geändert
        self.assertNotIn("stand", daten)                           # dann auch kein voller grüner Stand

    def test_teillauf_merkt_nur_seine_seiten_und_keinen_stand(self):
        """Ein Teillauf merkt nur die geprüften Seiten, nie den vollen Stand."""
        pruef_design.ergebnis_merken({"start": "a", "urlaub": "b"}, {"start": "a", "urlaub": "b"}, 0, ["urlaub"], "", self.merker)
        with open(self.merker, encoding="utf-8") as f:
            daten = json.load(f)
        self.assertEqual(daten, {"seiten": {"urlaub": "b"}})

    def test_vor_dem_bau_ueberspringt_gruenen_stand(self):
        """vor_dem_bau meldet einen schon ohne Befund geprüften Stand und startet pruefen() nicht; ein anderer Stand wird geprüft."""
        with mock.patch.object(pruef_design, "MERKER", self.merker), mock.patch.object(pruef_design, "_stand", return_value="s1"), \
                mock.patch.object(pruef_design, "pruefen", return_value=0) as pruefen:
            pruef_design.ergebnis_merken({"start": "a"}, {"start": "a"}, 0, ["start"], "s1", self.merker)
            with contextlib.redirect_stdout(io.StringIO()) as aus:
                pruef_design.vor_dem_bau()
            pruefen.assert_not_called()
            self.assertIn("schon ohne Befund geprüft", aus.getvalue())
        with mock.patch.object(pruef_design, "MERKER", self.merker), mock.patch.object(pruef_design, "_stand", return_value="s2"), \
                mock.patch.object(pruef_design, "pruefen", return_value=0) as pruefen:
            pruef_design.vor_dem_bau()
            pruefen.assert_called_once()

    def test_vor_dem_bau_ohne_bezug(self):
        """Das Release-Gate vergleicht nur mit den Referenzen, nie automatisch mit dem letzten grünen Lauf (der kann vor einem --erneuern liegen)."""
        with mock.patch.object(pruef_design, "MERKER", self.merker), mock.patch.object(pruef_design, "_stand", return_value="s4"), \
                mock.patch.object(pruef_design, "pruefen", return_value=0) as pruefen:
            pruef_design.vor_dem_bau()
        pruefen.assert_called_once_with([pruef_design.OHNE_BEZUG, pruef_design.GATE])

    def test_gate_ueberspringt_gruenen_stand(self):
        """pruefen(--gate) meldet einen schon ohne Befund geprüften Stand mit „0 Befunde“, ohne Node, Sperre oder Chrome (release.py nach einem
        Abbruch vor dem Bau: nur Tests oder Doku geändert, die Design-Prüfung läuft nicht noch einmal)."""
        with mock.patch.object(pruef_design, "MERKER", self.merker), mock.patch.object(pruef_design, "_stand", return_value="s5"), \
                mock.patch("shutil.which", return_value=None) as which:
            pruef_design.ergebnis_merken({"start": "a"}, {"start": "a"}, 0, ["start"], "s5", self.merker)
            with contextlib.redirect_stdout(io.StringIO()) as aus:
                self.assertEqual(pruef_design.pruefen([pruef_design.OHNE_BEZUG, pruef_design.GATE]), 0)
            which.assert_not_called()
            self.assertIn("schon ohne Befund geprüft", aus.getvalue())
            self.assertIn("0 Befunde", aus.getvalue())

    def _gruener_lauf(self, argumente: list) -> dict:
        """Lässt _pruefen mit argumente ohne Node und Chrome grün enden (Teile, Liste und Aufräumen ersetzt). -> Inhalt des Merkers."""
        liste = {"zustaende": {"start": "start"}, "kombis": [{"name": "hell-375", "gewaehlt": 1, "alle": 1, "bilder": False, "rundgang": False}]}
        with mock.patch.object(pruef_design, "MERKER", self.merker), mock.patch.object(pruef_design, "_stand", return_value="s6"), \
                mock.patch.object(pruef_design, "_liste", return_value=liste), \
                mock.patch.object(pruef_design, "seiten_summen", return_value={"start": "a"}), \
                mock.patch.object(pruef_design, "_teile_laufen", return_value=(0, [])), \
                mock.patch.object(pruef_design, "_lauf_vorbereiten"), mock.patch.object(pruef_design, "_uebergaben_loeschen"), \
                mock.patch.object(pruef_design, "geaendert_zusammenfuehren"), mock.patch.object(pruef_design, "dauern_zusammenfuehren"), \
                mock.patch.object(pruef_design, "dienst_fehler", return_value=False), mock.patch.object(pruef_design, "gruen_merken"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pruef_design._pruefen("node", argumente), 0)
        return pruef_design.json_lesen(self.merker)

    def test_stand_nur_mit_gate_bildern(self):
        """Ein voller Lauf ohne --gate-bilder vergleicht die Gate-Breiten nicht: er merkt die Seiten, aber keinen Stand (sonst melden
        --gate und vor_dem_bau sofort „0 Befunde“). Derselbe Lauf mit --gate-bilder merkt den Stand."""
        ohne = self._gruener_lauf([])
        self.assertEqual(ohne.get("seiten"), {"start": "a"})
        self.assertNotIn("stand", ohne)
        self.assertEqual(self._gruener_lauf([pruef_design.GATE_BILDER]).get("stand"), "s6")

    def test_version_tests_und_doku_aendern_den_stand_nicht(self):
        """Der Merker hängt nur an App, Anmeldedienst, Referenzen und Prüfwerkzeug: release.py setzt die Version (version_setzen.py) vor dem Bau,
        Tests und Doku ändern sich nebenher; das alles darf den grünen Stand nicht ungültig machen. Eine Datei unter app/web schon."""
        import version_setzen
        basis = os.path.dirname(os.path.dirname(self.merker))
        for name, text in (("app/urheber.py", 'PRUEFVERSION = "pruefversion"\nVERSION = "pruefversion"\nVEROEFFENTLICHT = "20261123.1730"\n'),("app/web/a.css", "body{}"), ("README.md", "Version 20261123.1730"),
                           ("DESKTOP.md", "x"), ("WEITERGABE.md", "x"), ("mobil/README.md", "x"), ("tests/test_a.py", "x")):
            _schreiben(os.path.join(basis, name), text)
        with mock.patch.object(pruef_design, "HIER", basis):
            stand = pruef_design._stand()
            version_setzen.setzen(datetime.datetime(2027, 1, 2, 3, 4), basis)
            _schreiben(os.path.join(basis, "tests", "test_a.py"), "y")
            _schreiben(os.path.join(basis, "ENTWICKLER.md"), "neu")
            self.assertEqual(pruef_design._stand(), stand)
            _schreiben(os.path.join(basis, "app", "web", "a.css"), "body{color:red}")
            self.assertNotEqual(pruef_design._stand(), stand)

    def test_vor_dem_bau_nennt_abbruch_nicht_befunde(self):
        """Lief die Prüfung nicht vollständig (Rückgabe 2: Sperre, Node fehlt, Teil abgebrochen), nennt der Abbruch des Baus das, nicht „Befunde“."""
        for code, erwartet, nicht in ((2, "nicht vollständig", "Befunde"), (1, "Befunde", "nicht vollständig")):
            with mock.patch.object(pruef_design, "MERKER", self.merker), mock.patch.object(pruef_design, "_stand", return_value="s3"),                     mock.patch.object(pruef_design, "pruefen", return_value=code), self.assertRaises(SystemExit) as ende:
                pruef_design.vor_dem_bau()
            self.assertIn(erwartet, str(ende.exception), code)
            self.assertNotIn(nicht, str(ende.exception), code)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class Teile(unittest.TestCase):
    """Anzahl der Teile nach Kernen und Speicher, Verteilung nach gemessener Dauer."""

    def test_abbruch_beendet_offene_teile(self):
        """Bricht das Warten ab (Ausnahme, Strg+C), beendet _teile_laufen die noch laufenden Teile, damit nach dem Freigeben der Sperre
        kein zweiter Lauf neben Waisen startet; ein schon beendetes Teil wird nicht noch einmal beendet. Unter Windows mit dem ganzen
        Prozessbaum (taskkill /T), sonst liefen Chrome und der Prüf-Dienst, die node gestartet hat, weiter."""
        for system in ("nt", "posix"):
            with self.subTest(system=system):
                fertig, offen = mock.Mock(), mock.Mock()
                fertig.wait.side_effect, fertig.poll.return_value = KeyboardInterrupt, 0
                offen.poll.return_value, offen.pid = None, 4711
                with mock.patch.object(pruef_design, "_teil_starten", side_effect=[fertig, offen]), \
                        mock.patch.object(pruef_design, "_freie_ports", return_value=[1, 2]), \
                        mock.patch.object(pruef_design.os, "name", system), \
                        mock.patch.object(pruef_design.subprocess, "run") as run, self.assertRaises(KeyboardInterrupt):
                    pruef_design._teile_laufen("node", [], [["a"], ["b"]], ["d1", "d2"])
                if system == "nt":
                    self.assertEqual(run.call_args.args[0], ["taskkill", "/T", "/F", "/PID", "4711"])
                    offen.terminate.assert_not_called()
                else:
                    run.assert_not_called()
                    offen.terminate.assert_called_once()
                fertig.terminate.assert_not_called()

    def test_teile_zahl(self):
        """Halb so viele Teile wie Kerne, mindestens MIN_TEILE, höchstens so viele, wie der Speicher trägt."""
        gb = 2 ** 30
        self.assertEqual(pruef_design.teile_zahl(16, 32 * gb), 8)
        self.assertEqual(pruef_design.teile_zahl(4, 32 * gb), 4)       # mindestens 4, wenn der Speicher reicht
        self.assertEqual(pruef_design.teile_zahl(None, None), 4)
        self.assertLess(pruef_design.teile_zahl(16, 2 * gb), 4)         # wenig freier Speicher: weniger Chrome gleichzeitig
        self.assertEqual(pruef_design.teile_zahl(16, 0), 1)

    def test_teile_grenze(self):
        """HO_DESIGN_TEILE begrenzt die Teile (weniger Chrome gleichzeitig, wenn nebenher anderes läuft); Unlesbares zählt nicht."""
        gb = 2 ** 30
        self.assertEqual(pruef_design.teile_zahl(16, 32 * gb, 3), 3)
        self.assertEqual(pruef_design.teile_zahl(16, 32 * gb, 20), 8)
        self.assertEqual(pruef_design.teile_grenze({"HO_DESIGN_TEILE": "4"}), 4)
        for wert in ("", "0", "-2", "vier"):
            self.assertIsNone(pruef_design.teile_grenze({"HO_DESIGN_TEILE": wert}))

    def test_verteilen_ausgeglichen_und_fest(self):
        """verteilen gibt bei gleicher Eingabe dieselbe Teilung, die längste Kombination zuerst, und lässt keine aus."""
        gewichte = {"a": 10, "b": 9, "c": 6, "d": 5, "e": 4, "f": 2}
        teile = pruef_design.verteilen(gewichte, 2)
        self.assertEqual(teile, pruef_design.verteilen(dict(reversed(gewichte.items())), 2))
        self.assertEqual(teile, [["a", "d", "e"], ["b", "c", "f"]])             # LPT, nicht optimal: [19, 17] statt [18, 18]

    def test_freie_ports_eindeutig(self):
        """Jeder Teil bekommt einen eigenen Anschluss, auch wenn noch kein Dienst gebunden hat. Der Ersatz-Sockel vergibt wie das System den
        kleinsten Anschluss, den gerade kein offener Sockel hält: Wer jeden Sockel gleich wieder schließt, bekäme achtmal denselben."""
        belegt = set()

        class Sockel:
            """Statt socket.socket: bind auf Anschluss 0 nimmt den kleinsten freien, close gibt ihn frei."""
            port = None

            def __enter__(self):
                """Sockel für with."""
                return self

            def __exit__(self, *_):
                """Ende von with: schließt."""
                self.close()

            def bind(self, adresse):
                """Nimmt den kleinsten Anschluss, den kein offener Sockel hält."""
                self.port = min(set(range(50000, 50100)) - belegt)
                belegt.add(self.port)

            def getsockname(self):
                """Adresse und Anschluss wie socket."""
                return ("127.0.0.1", self.port)

            def close(self):
                """Gibt den Anschluss frei."""
                belegt.discard(self.port)
        with mock.patch.object(pruef_design.socket, "socket", Sockel):
            ports = pruef_design._freie_ports(8)
        self.assertEqual(len(set(ports)), 8)
        self.assertEqual(belegt, set())                                    # danach sind alle wieder frei

    # Beispiel vom 06.12.2026: --nur "start/zutun|hilfe|einstellungen/geraete-update|sync" --gate-bilder (Name, gewählt, alle, Bilder, gemessene
    # Volldauer in s). Die Gate-Breiten 390/430/768/1920 waren im vollen Lauf viermal so teuer wie 375/1280; im Teillauf brauchten alle Kombinationen
    # mit Bildern gleich lang (rund 250 s je 93 Zustände, Bildzeiten der Runde). Skaliert verteilt lagen 11, 9, 5, 5, 2 und 2 Kombinationen in den Teilen.
    BEISPIEL_NUR = [
        ("handy-360-dunkel", 93, 508, False, 456), ("handy-360-hell", 93, 508, False, 456), ("handy-375-dunkel", 93, 522, True, 927),
        ("handy-375-hell", 93, 522, True, 747), ("handy-390-dunkel", 93, 508, True, 3026), ("handy-390-hell", 93, 508, True, 3060),
        ("handy-430-dunkel", 93, 508, True, 3067), ("handy-430-hell", 93, 508, True, 3018), ("handy-768-dunkel", 93, 508, True, 3030),
        ("handy-768-hell", 93, 508, True, 3070), ("web-1280-dunkel", 93, 518, True, 853), ("web-1280-hell", 93, 518, True, 709),
        ("web-1920-dunkel", 93, 504, True, 3200), ("web-1920-hell", 93, 504, True, 3279), ("handy-812-quer-dunkel", 93, 507, False, 447),
        ("handy-812-quer-hell", 93, 507, False, 417), ("handy-375-tastatur-dunkel", 18, 62, False, 59),
        ("handy-375-schrift130-dunkel", 93, 507, False, 432), ("handy-375-schrift200-dunkel", 93, 507, False, 437),
        ("handy-768-schrift130-dunkel", 93, 507, False, 423), ("web-1280-schrift130-dunkel", 93, 503, False, 516),
        ("web-985-zoom130-dunkel", 93, 503, False, 539), ("handy-640-zoom200-dunkel", 93, 507, False, 536),
        ("web-1280-akzente-hell", 2, 34, False, 85), ("web-1280-akzente-dunkel", 2, 34, False, 84), ("handy-375-akzente-hell", 2, 33, False, 82),
        ("handy-375-akzente-dunkel", 2, 33, False, 83), ("web-1280-glas-aus-dunkel", 1, 17, False, 26), ("handy-375-glas-aus-hell", 1, 17, False, 27),
        ("handy-375-glas-aus-auto-dunkel", 1, 17, False, 27), ("web-1280-bewegung-reduziert-dunkel", 1, 15, False, 16),
        ("web-1280-bewegung-normal-dunkel", 1, 15, False, 19), ("web-1280-druck-dunkel", 1, 15, False, 13), ("web-1280-druck-auto-dunkel", 1, 15, False, 13)]

    def test_teillauf_teile_gleich_lang(self):
        """Teillauf (--nur): Gewicht aus gewählten Zuständen und Bildern, nicht aus der Volldauer; gleich teure Kombinationen wiegen gleich,
        und die sechs Teile liegen höchstens Faktor 1,5 auseinander (gemessen an der Zahl der Aufnahmen: Zustände, Bilder doppelt).
        Altes Format der Dauern (Sekunden je Kombination) zählt nicht als Messung: geprüft wird die Schätzung."""
        kombis = [{"name": n, "gewaehlt": g, "alle": a, "bilder": b, "rundgang": False} for n, g, a, b, _ in self.BEISPIEL_NUR]
        dauern = {n: d for n, *_, d in self.BEISPIEL_NUR}
        gewichte = pruef_design.gewichte(kombis, dauern)
        self.assertEqual(gewichte["handy-390-dunkel"], gewichte["handy-375-hell"])
        kosten = {k["name"]: k["gewaehlt"] * (2 if k["bilder"] else 1) for k in kombis}
        last = [sum(kosten[n] for n in teil) for teil in pruef_design.verteilen(gewichte, 6)]
        self.assertLessEqual(max(last) / min(last), 1.5, last)

    def test_dauern_zusammenfuehren(self):
        """Dauern der Teile ergänzen die gemerkten; fehlende Dateien zählen nicht."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        ziel, teil = os.path.join(ordner, "dauer.json"), os.path.join(ordner, "teil-1.json")
        with open(ziel, "w", encoding="utf-8") as f:
            json.dump({"a": {"je": 5}, "b": {"je": 6}}, f)
        with open(teil, "w", encoding="utf-8") as f:
            json.dump({"b": {"je": 7}}, f)
        pruef_design.dauern_zusammenfuehren([teil, os.path.join(ordner, "fehlt.json")], ziel)
        with open(ziel, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"a": {"je": 5}, "b": {"je": 7}})


# Zustandsnamen je Phase vor der Teilung auf zustaende/*.mjs (19.11.2026, aus pruef_design.mjs: LEER, DEMO, ROT);
# Runde 2.1: Seite abgleich heißt sync, dazu sync/weiterleitung (#/abgleich führt nach #/sync)
# Runde 2.8 D0: leiste/abstand, start/kachel-hilfe, start/kachel-gedrueckt, einstellungen/aussehen-akzent-*, je Hauptseite „<Seite>/kombi“ (nur in den Sonder-Kombinationen)
# 22.11.2026: start/neue-version (Band „Neue Version bereit“ der Web-App)
# 22.11.2026: einstellungen/aussehen-abmeldefrage, start/abmelden-frage(-menue) (Rückfrage vor dem Abmelden)
# 22.11.2026: hilfe/lizenzen („Über diese App“ → „Fremde Bausteine und Lizenzen“, Übersicht geladen), danach hilfe/lizenztext (Lizenztext im Blatt)
# 22.11.2026: hilfe/rundgang (Rundgang aus der Hilfe gestartet)
# 22.11.2026: jahr/rueckblick (Jahresrückblick: Krank-Kachel, Jahres-PDF, Gleitzeit-Verlauf auf der Seite Jahr)
# 22.11.2026: start/angeordnet, einstellungen/aussehen-anordnen (Übersicht anordnen: eine Karte aus, eine verschoben; Karte in Aussehen)
# Auftrag 29.11. auswertung: steuer/ohne-elternzeit, steuer/mit-elternzeit, monatsnachweis/nur-zutreffend (nur zutreffende Zeilen und Summen)
# Debugging 29.11. exportkuerz: monatsnachweis/angespart-getrennt (Angesparter Urlaub als eigene Summe), monatsnachweis/zaehlt-nicht (Hinweis alter Tag)
# 23.11.2026: start/anordnen-knopf, woche/wochenziel-marke-rand, steuer/startwerte-ohne-krank (Knopf „Anordnen“, Marke am Rand, Startwert Krank 0)
# 22.11.2026: leer/sync-github-verbunden, leer/sync-konflikt, leer/sync-einrichten-github (Bilder im Wiki, werkzeuge/bauen/wiki_bilder.py)
# 23.11.2026: start/warnung-unter-quote, start/paar, start/stempel-ohne-band (Übersicht: Warnung unter der Quote, Gleitzeit und Woche als Paar, kein Band)
# 23.11.2026 (Kacheln paarweise): start/paar ersetzt durch start/kacheln-paarweise und start/kacheln-grosse-schrift
# 23.11.2026 (Hilferunde): hilfe/suche, hilfe/suche-leer, hilfe/aus-seite (über das „?“ der Woche), woche/hilfe-knopf (Knopf und Rückweg)
# 23.11.2026 (Bilder im Wiki je Abschnitt, werkzeuge/bauen/wiki_bilder.py): leer/einstellungen-geraet-entfernen-rueckfrage, leer/sync-einrichten-koppeln-android,
# leer/sync-koppeln-code, leer/sync-iphone-bedienen, leer/sync-browser-dateien, leer/sync-webapp-github, leer/sync-github-fehler, leer/sync-cloud-ordner-android,
# leer/sync-server-ohne-anmeldung, leer/sync-anderes-geraet-wartet, leer/einstellungen-admin-passwort-offen, leer/einstellungen-admin-neu-zu,
# leer/einstellungen-admin-papierkorb-rueckfrage, leer/einstellungen-admin-letzter-admin, leer/start-demo-angebot, start/zutun-neue-version,
# start/zutun-anderes-geraet, start/zutun-spaeter-fokus, start/sprung-fokus, start/stempel-modul-aus, start/browser-wahl, start/als-app-ablegen, monat/tag-angespart,
# monat/tag-ueber-10, einstellungen/aussehen-zeitformat, einstellungen/regeln-ab-datum, einstellungen/regeln-ho-modus, einstellungen/feiertag-eigener,
# urlaub/angespart-konten, urlaub/familientage-an, woche/sichern-band, sicherung/wiederherstellen-rueckfrage, sicherung/app-pruefen-ok, sicherung/handy-android,
# sicherung/handy-browser, sicherung/browser-passwort
# Debugging 29.11.2026 (androidabh): hilfe/widget-android (Abschnitt Widget am Startbildschirm, nur Android)
# 29.11.2026 (Debugging, wiederherstellen): hilfe/wiederherstellen (Anleitung Wiederherstellen Schritt für Schritt offen)
# 29.11.2026 (Auftrag 29.11. aufraeumen): einstellungen/aussehen-glas (Glas nur An/Aus), hilfe/was-ist-neu (Hinweis mit Wiki-Link statt Rundgang)
# 23.11.2026 (Tag live): start/gleitzeit-sprung (Kachel Gleitzeit führt zum Gleitzeit-Verlauf der Woche), tag/stempel-laeuft-live (Tag mit laufender Uhr)
# 23.11.2026: start/zutun-ausgeblendet („Zu tun“ unter Übersicht anordnen aus heißt ganz aus, Warnung zur Grenze an der Quote)
# 23.11.2026 (Wiki-Prüfung): hilfe/erste-schritte-knopf (Gruppe Erste Schritte mit Knopf „Rundgang starten“, ohne Rundgang)
# 23.11.2026 (Gruppen der Hilfe einklappbar): hilfe/alle-zu (ab Werk alle Gruppen zu)
# 29.11.2026 (Debugging hilfesuche): hilfe/suche-treffer, hilfe/suche-umlaut, hilfe/treffer-gleiche-adresse, hilfe/haeufige-fragen
# 23.11.2026 (Einträge einzeln): tag/mehrere-eintraege (zwei Einträge am Tag einzeln unter der Tageszeile)
# 24.11.2026 (Übersicht und Stempeluhr): start/heute-laeuft ersetzt start/stempel-wochenziel; dazu start/beginn-korrigieren(-fehler), start/beginn-korrigiert,
# start/band-geteilt, start/gleittag-heute, start/wochenende-arbeit, start/gleitzeit-aus
# 24.11.2026 (Bilder ohne Fußzeile): fusszeile (nur die Fußzeile, in allen Standard-Kombinationen)
# 25.11.2026 (Suche, Auftrag A6): suche, suche/treffer, suche/demo, suche/keine-treffer, suche/laedt, suche/fehler (zustaende/suche.mjs)
# 25.11.2026 (Papierkorb für Tage): sicherung/papierkorb, sicherung/papierkorb-belegt, sicherung/papierkorb-leer
# 25.11.2026 (Auftrag A7, fehlende Tage): start/zutun-tage (viele fehlende Tage, je Tag ein Link zur Seite Tag); start/zutun-tage-alle („Alle Tage“ aufgeklappt)
# 26.11.2026 (Aussehen): einstellungen/aussehen-glas-aus (Schalter Glaseffekt wieder da), einstellungen/aussehen-hintergrund (Auswahl Hintergrund),
# start/ und monat/hintergrund-aurora, -uni (je neuer Hintergrund)
# 30.11.2026 (Audit 2, Runde 2): woche/sichern-band-rot (Band über der Rot-Grenze), leer/sync-fehler-je-ziel (Wolke rot, Karte nennt das Ziel).
# 29.11.2026 (Sicherungs-Erinnerung): woche/sichern-band-sync (mit eingerichtetem Synchronisieren kein Band zur Sicherung)
# 30.11.2026 (Android-Nacharbeit): suche/tastatur (Tableiste bei offener Bildschirmtastatur ausgeblendet)
# 29.11.2026 (Debugging 29.11. langzeit): sicherung/papierkorb-entfernt-am (jeder Eintrag nennt den Tag des Entfernens)
# 09.12.2026 (Modul Dienstbefreiung): sondertage/dienstbefreiung-aus (Modul aus: Karte weg)
# 16.12.2026 (Monatsnachweis ab Werk nur bei „Nur Büro“): monat/ohne-monatsnachweis, export/ohne-monatsnachweis (Modul aus)
# 10.12.2026 (Usability U2, U5, U8, U13): monat/nachweis-knopf, leer/start-einrichtung-6, leer/start-einrichtung-seit, start/menue-oft,
#   start/menue-oft-android, suche/zeitraum, suche/keine-treffer-zeitraum, suche/tippen
# 29.11.2026 (Auftrag 29.11. freizeit): sondertage/freizeit, sondertage/freizeit-leer (Karte Freizeitkonto), start/freizeit-kachel (Ziel Sondertage)
# 29.11.2026 (Auftrag, tagleer): tag/eintrag-neu entfällt („+ neuer Eintrag“ öffnet das Formular von „Bearbeiten“, Zustand tag/neuer-eintrag);
# neu tag/leer-heute, tag/leer-anderer-tag, tag/neuer-eintrag, tag/gleitzeit-verlauf-abstand, woche/andere-woche-leer, monat/leer-zukunft
# 29.11.2026 (Auftrag 29.11. geraete): leer/sync-dieses-geraet-ohne-sync, sync/dieses-geraet, sync/github-beschreibung, einstellungen/geraete-eigenes
# 29.11.2026 (Debugging 29.11. texte2): einstellungen/abschnitt-null-std (Abschnitts-Art mit „(0 Std.)“, Überlauf bei großer Schrift)
# 29.11.2026 (Auftrag 29.11. nachlauf): monat/gleitzeit-verlauf-zukunft (N1), woche/kommen-zeichnet-neu (N2)
# 29.11.2026 (Auftrag 29.11. nachlauf3): woche/laeuft-heute (Zeile „läuft“ unter heute)
# 29.11.2026 (Debugging einhaendig): start/pause-stempeltaste, start/kuerzel-pause, start/kuerzel-uebersicht, einstellungen/aussehen-kuerzel
# 29.11.2026 (Debugging altertag): tag/alter-tag-kein-werktag, woche/alter-tag-kein-werktag
# 16.12.2026 (Sichtung): tag/fehler-zeichnen, tag/vor-erfassungsbeginn
# 29.11.2026 (Debugging designfix): urlaub/elternzeit-gekuerzt in der Leer-Phase (echte Elternzeit und Regel; die Demo lässt Regeln nicht ändern)
# 29.11.2026 (Debugging brueckenez): urlaub/brueckentage-elternzeit davor (echte Elternzeit im Mai, kein Brückentag in ihr), tag/unbezahlt-urlaub-abgelehnt
# danach (Urlaub im echten Unbezahlten Urlaub abgelehnt)
# 29.11.2026 (Debugging designfix): tag/elternzeit-urlaub in der Leer-Phase (Urlaubstag in echter Elternzeit, Hinweis „Zählt nicht: Elternzeit“)
# 29.11.2026 (Debugging ezhinweis): woche/elternzeit-urlaub, monat/elternzeit-urlaub in der Leer-Phase, monat/alter-tag-kein-werktag (Raster)
# 29.11.2026 (Debugging ezhinweis, Runde 2):, urlaub/planen-alter-tag, dazu je …/kombi (6 Akzente) Restliste 30.11.: urlaub/planen-alter-tag-gewaehlt (+ /kombi)
# 16.12.2026 (Optimierung Punkt 14): urlaub/planen-monatswahl, urlaub/planen-monatswahl-gewaehlt (Monatswahl im Planen-Blatt)
# 29.11.2026 (Debugging oberflaeche2): start/sicherung-gelb, start/sicherung-rot, urlaub/planen-ohne-angespart in der Leer-Phase (echte Wegwerf-Daten)
# 30.11.2026 (Nacharbeit Abnahme, kleinkram): tag/zeitumstellung (Tageszeile mit „Zeitumstellung“), suche/adresse (#/suche/<Text> sucht gleich)
# 01.12.2026 (Liste der Geräte, Entscheidung des Entwicklers): leer/sync-geraete-name-gespeichert, leer/sync-geraete-name-fehler, sync/demo-geraete
# 01.12.2026 (Android, eigenes Netz): leer/sync-server-lokales-netz-oeffentlich (öffentliche Server-Adresse: kein Hinweis „Geräte in der Nähe“)
# 01.12.2026 (Android, Split-DNS): leer/sync-server-lokales-netz-fehlgeschlagen (öffentliche Adresse, Lauf gescheitert: Hinweis „Geräte in der Nähe“)
# 05.12.2026 (Design-Abdeckung): je Phase die Hintergrund-Zwillinge „<Zustand>/hintergruende“ (jede Akzentfarbe auf jedem Hintergrund) und
# start/, einstellungen/hintergrund-erkennbar (größter Farbabstand von 9 Punkten im ersten Bildschirm), nur in den Akzente-Kombinationen
# 06.12.2026 (Design-Abdeckung, Runde 2): start/hintergruende und einstellungen/ueber-leeren-rueckfrage/hintergruende auch in den Glas-aus-Kombinationen; Kanten (ganze Pixel) einmal je Hintergrund-Zwilling
# 05.12.2026 (Auftrag Brückentage: Top 3, Rest nach Datum, Status): urlaub/brueckentage-zwei-karten entfällt (nur das gezeigte Jahr), -lang heißt
# urlaub/brueckentage-alle (aufgeklappt); neu urlaub/brueckentage-top3, urlaub/brueckentage-eingetragen, urlaub/brueckentage-resturlaub
# 06.12.2026 (Entscheidung des Entwicklers, belegte Brückentage verschwinden): urlaub/brueckentage-alle-geplant (Leertext der Karte), urlaub/bruecke-tippen-planen (Tippen bucht)
# 05.12.2026 (UX-Prüfung, Punkte 7–14): leer/start-erststart-ruhig, start/zutun-kompakt, start/zutun-ausblenden-offen, jahr/vor-beginn-zusammen, sync/gesperrt-grund, woche/tage-vor-verlauf, export/klar
# 06.12.2026 (Nacharbeit UX-Prüfung, Punkt 11): jahr/volles-jahr-saeulen (12 Säulen, je mindestens 24 px)
# 06.12.2026 (Restpunkt 10): leer/sync-speicherorte-zuerst (ohne Speicherort stehen dessen Karten vor der Hauptkarte)
# 06.12.2026 (Update-Hinweis Server, nur Admins): start/zutun-neue-version-server (Knopf „Jetzt aktualisieren“ zur Zip des Servers)
# 05.12.2026 (Screenreader-Durchgang): start/stempel-gehen-fokus, start/aus-navigation, tag/eintrag-blatt-tastatur (nur mit --vorlesen, Schalter nurVorlesen)
# 10.12.2026 (Plan 09.12., Einstellungen ordnen U7, U9, U15): leer/einstellungen-module-daten, einstellungen/module-gruppe-offen, einstellungen/module-vorlage,
#   einstellungen/arbeitszeit-leiste, -rueckfrage, -gueltigkeiten; Demo: einstellungen/arbeitszeit-gruppen-offen, einstellungen/module-gruppen-offen
# 10.12.2026 (T6b „Jetzt auf Update prüfen“): einstellungen/ueber-update-jetzt-neu, -aktuell, -warten, -server, -web
# 10.12.2026 (Sicherheit, Netz und Handy-Zugang): leer/sync-heimnetz-frage (Frage nach dem eigenen Netz), leer/sync-iphone-handys (verbundene Handys),
# leer/sync-handy-abmelden-rueckfrage (Rückfrage beim Abmelden eines Handys), leer/sync-webapp-server-github (Web-App vom eigenen Server, GitHub noch verbunden)
# 10.12.2026 (Plan 09.12., Tagesblatt bedienen): start/zutun-nachtragen, tag/eingabe-kurzform, tag/enter-naechstes-feld, tag/nachtrag-weiter, krank/attest-nachtragen, krank/attest-blatt
# 10.12.2026 (Tagesblatt bedienen, Nacharbeit Runde 3): krank/attest-kid-erster-tag (Phase beginnt mit „Krank im Dienst“), start/beginn-korrigieren-kurzform,
# einstellungen/abschnitt-stunden-format
# 10.12.2026 (Plan 09.12., Kopf und Leiste D12, D15): start/schnell-symbol-abstand -> start/seitenleiste-gruppen, start/leiste-symbole -> start/kopf-symbole,
#   neu start/kopf-lange-titel, start/banner-einzeilig, start/menue-ansicht
# 10.12.2026 (Entscheidung des Entwicklers: nur Dunkel, Standard-Hintergrund und Standard-Akzent): Zwillinge „/akzente“, „/hintergruende“ und
#   start/hintergrund-*, monat/hintergrund-* entfallen; neu je Vertreter der Kanten-Zwilling „<Zustand>/kanten“
# 12.12.2026 (Hilfe-Lücken N3): hilfe/zutun-liste (Abschnitt „Zu tun“ offen, Einträge als Liste)
# 17.12.2026 (Fix-Release, Hilfe nach Stilblatt): hilfe/notiz (Abschnitt „Wozu dient die Notiz?“ offen, Orte als Liste)
# 13.12.2026 (Funde G1, G4): start/gleitzeit-skala-gross, start/gleitzeit-ohne-grenzen-*, woche/gleitzeit-verlauf-ohne-grenzen
# 14.12.2026 (Quote, Monat und Jahr live): start/stempel-laeuft-quote, monat/stempel-laeuft-liste
# 13.12.2026 (N15c E-Mail-Versand in der App einrichten): leer/einstellungen-admin-mail-gespeichert, -kaputt, -einrichten-fehler, -test
# 14.12.2026 (Auftrag E1, Live-Stand): start/tab-name-einzeilig (Tab heißt „Live-Stand“, kein Name der Tableiste bricht um)
# 16.12.2026 (laufende Stempeluhr im Sync): start/zutun-uhr-verworfen (verdrängte Uhr in „Zu tun“)
# 16.12.2026 (Fund 6, ‹ › im Tag-Blatt): tag/blatt-blaettern, monat/tag-blatt-blaettern
# 16.12.2026 (Bedienung, Android): einstellungen/aussehen-uhrmeldung (Schalter „Benachrichtigung, solange die Uhr läuft“)
# 16.12.2026 (Bedienung, Monatsnachweis): monatsnachweis/vormonat-vorbelegt (in den ersten Tagen ist der Vormonat vorbelegt)
# 16.12.2026 (Debugging Erfassung und Start): einstellungen/startwerte-jahr-tippen, einstellungen/startwerte-vorschlag, tag/vor-beginn-frage, leer/start-uhr-ohne-demo
# 16.12.2026 (Sync-Einrichtung): leer/sync-jetzt-fehlgeschlagen, leer/sync-jetzt-wartet, leer/sync-ordner-entfernt, leer/sync-server-ohne-passwort, leer/sync-einrichten-4-wartet, leer/sync-einrichten-3-server-ohne-passwort, leer/sync-einrichten-3-dateien-da
# 16.12.2026 (Web-Sync): leer/sync-ergebnis, leer/sync-anmeldung-abgelaufen, start/sync-wolke-ohne-zeit
# 20.12.2026 (Sync-Takt 10 Minuten): start/sync-wolke-wartet (Wolke gelb, wenn der letzte Sync länger als 15 Minuten her ist)
# 16.12.2026 (Debugging Auswertung): export/kalender-leer, sicherung/wiederherstellen-falsche-datei
# 16.12.2026 (Abnahme Jahre vor dem Erfassungsbeginn): jahr/vor-beginn, urlaub/vor-beginn, sondertage/vor-beginn (nur der Satz statt Zahlen, Konten und Zählern)
# 16.12.2026 (Zeiträume vor dem Erfassungsbeginn): monat/vor-beginn, woche/vor-beginn (Satz über den Tagen), krank/vor-erfassung, steuer/vor-beginn (nur der Satz)
# 16.12.2026 (Sicherheit Punkt 14, Einladung): leer/einstellungen-admin-einladung, leer/einstellungen-admin-einladung-code, Phase einladung
# 16.12.2026 (Notiz Heute): start/heute-notiz-leer, start/heute-notiz-offen, start/heute-notiz-gespeichert
# 19.12.2026 (Folgepunkte Tag-Spalte): tag/daneben-fehler-schrift130, tag/daneben-fehler-schrift200 (Fokus und Meldung in der rollenden Karte)
# 24.12.2026 („Gehen vergessen?“ als Modul): start/gehen-vergessen-spaeter („Später“ gilt für die ganze Uhr, um 10:00 keine zweite Frage)
# 26.12.2026 (Durchgang 4 Rechenkern): start/stempel-beginn-kuenftig (Blatt der Uhr mit Beginn an einem künftigen Tag)
PHASEN_VOR_DER_TEILUNG = {
    "leer": """
leer/start leer/tag leer/woche leer/monat leer/horest leer/jahr leer/urlaub leer/krank leer/sondertage leer/monatsnachweis leer/export leer/steuer
leer/sicherung leer/sync leer/einstellungen leer/hilfe leer/sync-passwort-zu-kurz leer/sync-passwort-gesetzt leer/sync-passwort-feld-fokus
leer/sync-passwort-neu-offen leer/sync-passwort-neu-zu-kurz leer/sync-abgeglichen leer/sync-automatisch-an leer/sync-status-andere-offen leer/sync-status-rot
leer/sync-status-aktiv-oben start/seitenleiste-gruppen start/seitenleiste-statusleiste start/tableiste-schrift-200 leiste/passt start/kopf-symbole start/kopf-lange-titel start/banner-einzeilig leiste/abstand start/tab-name-einzeilig
leer/einstellungen-person leer/einstellungen-person-mail leer/einstellungen-geraete-leer leer/einstellungen-geraet-entfernen-rueckfrage leer/einstellungen-sitzungen-liste leer/einstellungen-sitzungen-leer
leer/einstellungen-sitzungen-abmelden-rueckfrage leer/einstellungen-sitzungen-fehler leer/einstellungen-arbeitszeit
einstellungen/arbeitszeit-vorlage leer/einstellungen-module leer/einstellungen-module-daten einstellungen/module-gruppe-offen einstellungen/module-vorlage
leer/einstellungen-demo leer/einstellungen-mit-sync einstellungen/regeln-kind-krank-limit einstellungen/regeln-kind-krank-folgejahr
einstellungen/regeln-kind-krank-wechsel einstellungen/arbeitszeit-kappzeit einstellungen/arbeitszeit-alarmrecht einstellungen/arbeitszeit-mitternacht-kapp einstellungen/arbeitszeit-folgejahr
einstellungen/regeln-zusatzurlaub einstellungen/regeln-elternzeit-kuerzen einstellungen/regeln-gleitzeit-grenzen einstellungen/regeln-gleitzeit-grenzen-null
einstellungen/regeln-gleitzeit-grenzen-fehler einstellungen/regeln-ab-datum-fehler einstellungen/arbeitszeit-leiste einstellungen/arbeitszeit-rueckfrage
einstellungen/arbeitszeit-gueltigkeiten einstellungen/regeln-dienstverhaeltnis einstellungen/regeln-dienstverhaeltnis-fehler
einstellungen/regeln-dienstverhaeltnis-eigen einstellungen/regeln-kappung einstellungen/regeln-kappung-fehler einstellungen/feiertage
einstellungen/feiertag-fehler einstellungen/abschnitt-teilzeit-stunden einstellungen/abschnitt-stunden-teilweise einstellungen/abschnitt-stunden-format
einstellungen/abschnitt-abbrechen-fragt einstellungen/abschnitt-weg1 einstellungen/startwerte einstellungen/startwerte-fehler einstellungen/startwerte-01-01
einstellungen/startwerte-jahr-tippen einstellungen/startwerte-vorschlag einstellungen/person-neuer-stand einstellungen/person-nachweis-kopf einstellungen/person-nachweis-kopf-fehler einstellungen/geraete-update-an
einstellungen/geraete-update-aus einstellungen/geraete-update-bereit
einstellungen/geraete-update-selbst-an einstellungen/geraete-update-fehler einstellungen/geraete-update-auto-aus
einstellungen/geraete-update-link einstellungen/geraete-update-installiert einstellungen/geraete-update-erlaubnis einstellungen/ueber-update-jetzt-neu
einstellungen/ueber-update-jetzt-aktuell einstellungen/ueber-update-jetzt-warten einstellungen/ueber-update-jetzt-server einstellungen/ueber-update-jetzt-web
einstellungen/ueber-leer einstellungen/ueber-pruefversion einstellungen/ueber-fehler einstellungen/ueber-leeren-rueckfrage leer/sync-desktop-wolke
leer/sync-server-anmeldung leer/sync-server-abgemeldet leer/sync-server-lokales-netz-android leer/sync-server-lokales-netz-oeffentlich
leer/sync-server-lokales-netz-fehlgeschlagen leer/sync-server-fehler leer/sync-andere-geraete leer/sync-geraet-entfernen-rueckfrage leer/sync-github-verbunden
leer/sync-konflikt leer/sync-freigabe-pausiert leer/sync-freigabe-an leer/sync-koppeln-rueckfrage leer/sync-uebersprungen leer/sync-fehler-je-ziel
leer/sync-ablage-abgewiesen leer/sync-jetzt-fehlgeschlagen leer/sync-jetzt-wartet leer/sync-ordner-entfernt leer/sync-server-ohne-passwort leer/sync-speicherorte-zuerst leer/sync-noch-kein-geraet leer/sync-einrichten-1 leer/sync-einrichten-2 leer/sync-einrichten-3
leer/sync-einrichten-4 leer/sync-einrichten-4-wartet leer/sync-einrichten-3-server-ohne-passwort leer/sync-einrichten-3-dateien-da leer/sync-einrichten-koppeln-android
leer/sync-einrichten-ordner-android leer/sync-einrichten-github leer/sync-koppeln-code leer/sync-iphone-bedienen
leer/sync-heimnetz-frage leer/sync-iphone-handys leer/sync-handy-abmelden-rueckfrage leer/sync-browser-dateien leer/sync-webapp-github
leer/sync-webapp-server-github leer/sync-github-fehler leer/sync-cloud-ordner-android leer/sync-server-ohne-anmeldung leer/sync-anderes-geraet-wartet
leer/sync-dieses-geraet-ohne-sync leer/sync-geraete-name-gespeichert leer/sync-geraete-name-fehler leer/sync-ergebnis leer/sync-anmeldung-abgelaufen leer/einstellungen-sitzungen-admin-rueckfrage leer/einstellungen-admin leer/einstellungen-admin-mail-versand leer/einstellungen-admin-mail-einrichten leer/einstellungen-admin-mail-gespeichert leer/einstellungen-admin-mail-kaputt
leer/einstellungen-admin-mail-einrichten-fehler leer/einstellungen-admin-mail-test leer/einstellungen-admin-mail leer/einstellungen-admin-mail-fehler leer/einstellungen-admin-passwort-regeln leer/einstellungen-admin-passwort-regeln-fehler leer/einstellungen-admin-code leer/einstellungen-admin-einladung leer/einstellungen-admin-einladung-code
leer/einstellungen-admin-passwort-offen leer/einstellungen-admin-neu-zu leer/einstellungen-admin-papierkorb-rueckfrage leer/einstellungen-admin-letzter-admin
leer/einstellungen-admin-sperren leer/einstellungen-admin-sperren-leer leer/einstellungen-admin-sperren-rueckfrage leer/einstellungen-admin-sperren-fehler leer/einstellungen-profil-aus leer/start-einrichtung-0 leer/start-einrichtung-1 leer/start-einrichtung-2 leer/start-einrichtung-3 leer/start-einrichtung-4
leer/start-einrichtung-5 leer/start-einrichtung-6 leer/start-erststart-ruhig leer/start-einrichtung-seit leer/start-einrichtung-fehler
leer/start-einrichtung-zurueck leer/start-einrichtung-vorlage leer/start-einrichtung-dienst leer/start-umzug leer/start-umzug-fern leer/start-rundgang-1
leer/start-rundgang-2 leer/start-rundgang-3 leer/start-rundgang-4 leer/start-rundgang-5 leer/start-rundgang-angebot leer/start-demo-angebot
leer/start-erster-eintrag leer/start-uhr-ohne-demo leer/start-mit-sync leer/start-gehen-rueckgaengig leer/monatsnachweis-kopf-fehlt urlaub/brueckentage-elternzeit urlaub/elternzeit-gekuerzt start/sicherung-gelb
start/sicherung-rot urlaub/planen-ohne-angespart tag/elternzeit-urlaub tag/unbezahlt-urlaub-abgelehnt woche/elternzeit-urlaub monat/elternzeit-urlaub
einstellungen/ueber-leeren-rueckfrage/kanten
""".split(),                                                  # dazu die Akzent-Zwillinge (Debugging 29.11. designabdeckung)
    "demo": """
start tag woche monat horest jahr urlaub krank sondertage monatsnachweis export steuer sicherung sync einstellungen hilfe start/aufgeklappt tag/aufgeklappt
woche/aufgeklappt monat/aufgeklappt horest/aufgeklappt jahr/aufgeklappt urlaub/aufgeklappt krank/aufgeklappt sondertage/aufgeklappt monatsnachweis/aufgeklappt
export/aufgeklappt steuer/aufgeklappt sicherung/aufgeklappt sync/aufgeklappt einstellungen/aufgeklappt hilfe/aufgeklappt fusszeile start/live-punkt-laeuft start/live-punkt-aus start/vorschau-beim-start start/zutun-nachtsicherung start/zutun-probe
start/zutun-laufende-uhr start/zutun-uhr-verworfen start/zutun start/gleitzeit-kappung start/gleitzeit-laeuft start/freizeit-laeuft start/gleitzeit-skala start/gleitzeit-skala-gross start/gleitzeit-ohne-grenzen-nur-plus start/gleitzeit-ohne-grenzen-nur-minus
start/gleitzeit-ohne-grenzen-gemischt start/gleitzeit-ohne-grenzen-gross start/zutun-tage start/zutun-tage-alle start/zutun-nachtragen start/zutun-kompakt
start/zutun-ausblenden-offen start/zutun-leer start/reihenfolge start/angeordnet start/zutun-ausgeblendet start/anordnen-knopf start/gleitzeit-sprung
start/warnung-unter-quote start/kacheln-paarweise start/kacheln-grosse-schrift start/stempel-ohne-band start/zahl-am-symbol start/kachel-fokus
start/kachel-hilfe start/kachel-gedrueckt start/weiterleitungen start/zutun-neue-version start/zutun-neue-version-server start/zutun-anderes-geraet
start/zutun-update-erlaubnis start/zutun-spaeter-fokus start/sprung-fokus start/stempel-modul-aus start/browser-wahl start/als-app-ablegen start/menue
start/menue-oft start/menue-ansicht start/menue-oft-android start/abmelden start/abmelden-menue start/menue-schliessen start/stempel-blatt start/stempel-fehler
start/stempel-beginn-fokus start/kommen-ort-buero start/offline-erneut start/zutun-oben start/stempel-laeuft start/sync-wolke-ohne-zeit start/sync-wolke-wartet tag/stempel-laeuft woche/stempel-laeuft monat/stempel-laeuft monat/stempel-laeuft-liste horest/stempel-laeuft jahr/stempel-laeuft
urlaub/stempel-laeuft krank/stempel-laeuft sondertage/stempel-laeuft monatsnachweis/stempel-laeuft export/stempel-laeuft steuer/stempel-laeuft
sicherung/stempel-laeuft sync/stempel-laeuft einstellungen/stempel-laeuft hilfe/stempel-laeuft start/gehen-uhrzeit start/leiste-aktiv-pille
start/kopfleiste-reihenfolge start/kopfleiste-feste-plaetze start/stempel-gehen-blatt start/stempel-gehen-fehler start/stempel-gehen-ende-vor-beginn start/stempel-gehen-ok start/frage-verwerfen
start/frage-verwerfen-daumen start/stempel-verworfen start/stempel-verworfen-rueckgaengig start/stempel-gehen-fokus start/aus-navigation start/heute-laeuft
start/beginn-korrigieren start/beginn-korrigieren-fehler start/beginn-korrigieren-kurzform start/beginn-korrigiert start/band-geteilt monat/tag-blatt
monat/tag-blatt-blaettern monat/tag-blatt-zurueck monat/tag-kommen-gehen monat/tag-fehler monat/tag-speichern-speicher-voll monat/tag-speichern-ohne-netz monat/tag-bloecke
monat/tag-bloecke-fehler monat/tag-krank-attest monat/tag-angespart monat/tag-ueber-10 monat/tag-notiz-fokus monat/tag-ho-fokus monat/lange-notiz monat/kalender
monat/tag-sprung monat/kennzahlen-gerollt monat/kennzahlen-passt monat/gewischt monat/heute tag/laufende-uhr-ho-375 tag/gleitzeit-verlauf tag/zeitumstellung
tag/geleert-papierkorb-link tag/dienstbefreiung-gekappt tag/fehler-am-feld tag/eingabe-kurzform tag/enter-naechstes-feld tag/nachtrag-weiter tag/nachtrag-notiz-fokus tag/blatt-neuer-stand tag/blatt-aenderung-rueckfrage tag/blatt-blaettern tag/blatt
tag/blatt-schliessen-daumen tag/daneben tag/daneben-mit-abmelden tag/daneben-fehler tag/daneben-fehler-schrift130 tag/daneben-fehler-schrift200 tag/daneben-verwerfen tag/daneben-zuruecksetzen-fragt
tag/daneben-breitenwechsel tag/blaettern tag/stempel-laeuft-live tag/mehrere-eintraege tag/eintrag-blatt tag/eintrag-blatt-tastatur tag/eintrag-ohne-uhrzeit
tag/eintrag-laufende-uhr tag/tagesgrenze-9h tag/tagesgrenze-930 tag/leer-heute tag/leer-anderer-tag tag/neuer-eintrag tag/gleitzeit-verlauf-abstand
tag/leer-drei-zahlen woche/andere-woche-leer monat/leer-zukunft monat/gleitzeit-verlauf-zukunft woche/kommen-zeichnet-neu woche/laeuft-heute
tag/alter-tag-kein-werktag tag/fehler-zeichnen tag/vor-erfassungsbeginn woche/alter-tag-kein-werktag monat/alter-tag-kein-werktag urlaub/planen-alter-tag urlaub/planen-alter-tag-gewaehlt woche/tag-sprung
urlaub/erweitert urlaub/zusatzurlaub urlaub/mit-planung urlaub/planung-link urlaub/ohne-planung urlaub/ohne-gleittage urlaub/planen-blatt urlaub/planen-monatswahl urlaub/planen-monatswahl-gewaehlt urlaub/planen-bleiben
urlaub/planen-aufteilung urlaub/brueckentage urlaub/brueckentage-top3 urlaub/brueckentage-alle urlaub/brueckentage-eingetragen urlaub/brueckentage-alle-geplant
urlaub/bruecke-tippen-planen urlaub/brueckentage-resturlaub urlaub/anspruch-von-hand urlaub/anspruch-wieder-nach-regel urlaub/krank-und-sondertage-aus
urlaub/krank-aus urlaub/planung-eingetragen-rueckgaengig urlaub/resturlaub-behalten
urlaub/brueckentage-sortiert urlaub/planung-feiertag urlaub/blatt-esc urlaub/bruecke-rueckfrage urlaub/resturlaub-frist einstellungen/aussehen
einstellungen/aussehen-akzent-blau einstellungen/aussehen-akzent-orange einstellungen/aussehen-zurueck einstellungen/aussehen-schalter-zeile
einstellungen/aussehen-glas-aus einstellungen/aussehen-glas einstellungen/aussehen-hintergrund einstellungen/aussehen-abmeldefrage
einstellungen/aussehen-uhrmeldung einstellungen/aussehen-kuerzel einstellungen/aussehen-anordnen einstellungen/aussehen-anordnen-ziehen einstellungen/aussehen-ohne-sprung
einstellungen/aussehen-zeitformat-ohne-sprung einstellungen/aussehen-zeitformat einstellungen/regeln-ab-datum einstellungen/regeln-ho-modus
einstellungen/feiertag-eigener einstellungen/arbeitszeit einstellungen/arbeitszeit-gruppen-offen einstellungen/person einstellungen/module
einstellungen/module-gruppen-offen einstellungen/geraete einstellungen/demo-beenden einstellungen/aussehen-tableiste-ueber-schalter einstellungen/kombi urlaub/angespart-konten urlaub/familientage-an
urlaub/erweitert-aufgeklappt urlaub/minus-einfach urlaub/minus-erweitert urlaub/vor-beginn horest/quote-ring horest/erklaerung horest/prognose-automatisch horest/prognose-hand
horest/ohne-daten horest/ampel-gelb-jetzt-ueber horest/ampel-rot-urlaub krank/attest-nachtragen krank/attest-blatt krank/attest-kid-erster-tag krank/eintragen-blatt krank/phasen-gemischt krank/leer krank/phase-frei krank/vor-beginn krank/vor-erfassung
jahr/ampel-gelb-jetzt-ueber jahr/mit-startwerten jahr/vor-beginn-zusammen jahr/volles-jahr-saeulen jahr/gleitzeit-gekappt jahr/lange-werte jahr/quote-grosse-schrift jahr/ohne-spielraum jahr/ohne-homeoffice
jahr/rueckblick jahr/quote-ampel jahr/ist-zeit-auffuellung jahr/vergangen-ohne-ampel jahr/summe-lange-werte jahr/vor-beginn sondertage/zaehler sondertage/dienstbefreiung
sondertage/dienstbefreiung-aus sondertage/limit-erreicht
sondertage/zaehler-gesetzlich sondertage/limit-gesetzlich sondertage/freizeit sondertage/freizeit-leer sondertage/vor-beginn monat/prognose-monat monat/prognose-ohne-tempo-aufgeklappt monat/karten-entflochten
monat/zaehler-ohne-gleittage monat/tableiste-ueber-prognose monat/quote-ampel-gruen monat/quote-ampel-rot monat/ampel-ueber-ring monat/ampel-gelb-jetzt-ueber monat/ampel-rot-urlaub start/quote-ampel-gelb start/ampel-gelb-jetzt-ueber start/ampel-rot-urlaub start/quote-ampeln
start/quote-spalten-ohne-ampel-jahr start/quote-spalten-ohne-ring-monat start/quote-spalten-eigene-folge start/quote-grosse-schrift start/stempel-laeuft-quote start/hauptkarte start/heute-notiz-leer start/heute-notiz-offen start/heute-notiz-gespeichert
start/stempel-pause start/pause-offen start/stempel-pause-knopf start/pause-stempeltaste start/kuerzel-pause start/kuerzel-uebersicht start/kuerzel-fusszeile
start/kommen-blatt start/stempel-stopp-symbol start/stempel-ausgebucht start/gehen-rueckgaengig start/kommen-rueckgaengig start/hauptknopf-ein-ort-kommen start/hauptknopf-ein-ort-gehen start/hauptknopf-zwei-orte start/gehen-vergessen-abend
start/gehen-vergessen start/stempel-beginn-kuenftig start/gehen-vergessen-spaeter start/gleittag-heute start/wochenende-arbeit start/frei-wochenende start/frei-feiertag start/frei-teilzeit start/urlaub-bis
start/heute-arten
start/frei-uhr-laeuft start/gleitzeit-aus start/abmelden-frage start/abmelden-frage-menue start/neue-version
start/fehler-laden start/fehler-anmeldung-abgelaufen start/fehler-ohne-netz-letzter-stand start/freizeit-kachel sync/demo-meldung sync/demo-einrichten
sync/weiterleitung sync/dieses-geraet sync/gesperrt-grund sync/github-beschreibung sync/demo-geraete sync/gesundheit-gruen sync/gesundheit-gelb sync/gesundheit-alte-version sync/status-wartet einstellungen/geraete-eigenes
einstellungen/abschnitt-null-std monat/feiertag monat/gleitzeit-verlauf monat/raster monat/raster-fokus monat/liste monat/tag-krank-im-dienst
monat/tag-dienstbefreiung-stunden monat/raster-dienstbefreiung monat/nachweis-knopf monat/ohne-monatsnachweis monat/vor-beginn tag/kappzeit tag/pausen-luecke tag/pausen-pflichtpause tag/pausen-kappzeit
start/pflichtpause-vor start/pflichtpause-nach start/pflichtpause-blatt tag/kappzeit-ohne-leerkarte tag/leer-satz-einmal tag/blatt-schnellwahl tag/vor-beginn-frage tag/blatt-mehr
tag/blatt-zeiten tag/blatt-fehler-aufklappen tag/blatt-freigabe tag/blatt-urlaub-minus tag/gespeichert-rueckgaengig tag/blatt-vorlage-gerollt tag/blatt-x-fragt
tag/krank-im-dienst-handy woche/krank-im-dienst woche/tage-vor-verlauf woche/gleitzeit-verlauf woche/gleitzeit-verlauf-nur-minus
woche/gleitzeit-verlauf-ohne-grenzen woche/gleitzeit-verlauf-ohne-minus woche/gleitzeit-verlauf-pfeil woche/gleitzeit-gekappt woche/gleitzeit-tabelle woche/wochenziel woche/wochenziel-marke-rand
woche/sichern-band woche/sichern-band-rot woche/sichern-band-sync woche/hilfe-knopf woche/wochenende-erklaerung woche/vor-beginn export/ohne-monatsnachweis export/reiter-breite export/klar
export/kalender-leer export/module-aus steuer/zeitraeume steuer/mit-startwerten steuer/startwerte-ohne-krank steuer/ohne-elternzeit steuer/mit-elternzeit steuer/vor-beginn monatsnachweis/mit-zeiten
monatsnachweis/unterschrift monatsnachweis/vormonat monatsnachweis/vormonat-vorbelegt monatsnachweis/nur-zutreffend monatsnachweis/angespart-getrennt monatsnachweis/zaehlt-nicht
sicherung/nachtsicherung-fehler sicherung/probe-ok sicherung/probe-fehler sicherung/papierkorb sicherung/papierkorb-belegt sicherung/papierkorb-laufende-uhr sicherung/papierkorb-loeschen-frage sicherung/papierkorb-geloescht sicherung/papierkorb-leer
sicherung/papierkorb-entfernt-am sicherung/wiederhergestellt-uhr-beendet sicherung/wiederherstellen-rueckfrage sicherung/wiederherstellen-falsche-datei sicherung/app-pruefen-ok sicherung/handy-android
sicherung/handy-android-neu
sicherung/handy-browser sicherung/zsich-gewaehlt sicherung/drei-karten sicherung/erweitert-offen sicherung/browser-passwort sicherung/pruefen-leer
sicherung/pruefen-funde sicherung/pruefen-ignoriert sicherung/pruefen-ignorierte-offen sicherung/pruefen-alle-ignoriert sicherung/pruefen-laedt
sicherung/pruefen-laufende-uhr sicherung/wiederherstellen-laedt sicherung/handy-passwort-laedt sicherung/handy-laedt sicherung/handy-passwort-gespeichert sicherung/reiter-breite sicherung/app-pruefen start/jahreswechsel
start/jahreswechsel-teilweise start/stempel-aus-zutun hilfe/suche-treffer hilfe/suche-umlaut hilfe/treffer-gleiche-adresse hilfe/haeufige-fragen hilfe/alle-zu
hilfe/suche hilfe/suche-leer hilfe/aus-seite hilfe/kind-krank hilfe/rundgang hilfe/erste-schritte-knopf hilfe/lizenzen hilfe/lizenztext hilfe/was-ist-neu
hilfe/widget-android hilfe/wiederherstellen hilfe/zutun-liste hilfe/notiz hilfe/fusszeile-ohne-hilfe suche suche/treffer suche/demo suche/adresse suche/keine-treffer suche/laedt suche/tastatur suche/zeitraum
suche/keine-treffer-zeitraum suche/tippen suche/fehler start/kombi woche/kombi monat/kombi horest/kombi jahr/kombi urlaub/kombi urlaub/planen-alter-tag/kombi
urlaub/planen-alter-tag-gewaehlt/kombi krank/kombi export/kombi hilfe/kombi monat/alter-tag-kein-werktag/kombi start/kanten tag/kanten monat/kanten
einstellungen/kanten tag/blatt/kanten tag/daneben/kanten start/hintergrund-erkennbar einstellungen/hintergrund-erkennbar
""".split(),
    "rot": """
rot/start rot/monat rot/horest rot/jahr rot/steuer rot/monat-prognose-nicht-ausgleichbar
""".split(),
    "anmeldedienst": """
anmeldedienst/anmelden anmeldedienst/anmelden-name-eingegeben anmeldedienst/anmelden-fokus-name anmeldedienst/anmelden-fokus-passwort
anmeldedienst/anmelden-fehler anmeldedienst/neu-zu anmeldedienst/abmelden anmeldedienst/abmelden-fokus-haken anmeldedienst/abmelden-haken-an
anmeldedienst/abmelden-haken-an-fokus
""".split(),                                                  # Seiten des Anmeldedienstes (20.11.2026, zustaende/anmeldedienst.mjs)
    "anmeldung": """
anmeldung/neu anmeldung/neu-fokus-benutzer anmeldung/neu-mail-fehler anmeldung/neu-passwort-regeln anmeldung/passwort-festlegen-code anmeldung/passwort-festlegen-code-fehler
""".split(),                                                  # Neu anlegen, Passwort festlegen mit Einmal-Code (Runde 2.5, zustaende/anmeldung.mjs)
    "mail": """
anmeldung/mail-anmelden anmeldung/mail-vergessen anmeldung/mail-vergessen-gesendet anmeldung/mail-neu anmeldung/mail-neu-gesendet anmeldung/mail-bestaetigen anmeldung/mail-bestaetigen-fehler
anmeldung/mail-bestaetigen-vergeben anmeldung/mail-zuruecksetzen anmeldung/mail-zuruecksetzen-fehler anmeldung/mail-link-ungueltig anmeldung/mail-passwort-geaendert
anmeldung/mail-adresse-bestaetigen anmeldung/mail-adresse-bestaetigt
""".split(),                                                  # mit E-Mail-Versand (N15, zustaende/anmeldung.mjs MAIL)
    "einladung": """
anmeldung/einladung-anmelden anmeldung/einladung-neu anmeldung/einladung-falsch
""".split(),                                                  # Neu anlegen nur mit Einladung (Sicherheit Punkt 14, zustaende/anmeldung.mjs EINLADUNG)
}


# Umgebungsvariablen für Läufe in Hell, anderem Akzent oder Hintergrund (pruef_design.mjs) und die Schalter, ohne die ein solcher Lauf abbricht
AUSSEHEN_VARIABLEN = ("PRUEF_FARBE", "PRUEF_AKZENT", "PRUEF_HINTERGRUND")
NICHT_STANDARD_SCHALTER = ("--ohne-bildbefund", "--runde", "hell-pruefung")


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class Liste(unittest.TestCase):
    """pruef_design.mjs --liste: Zustände mit ihrer Seite und die Kombinationen, ohne Chrome zu starten."""

    def liste(self, *argumente):
        """Ruft pruef_design.mjs mit --liste auf und liefert die gelesene JSON-Liste."""
        aus = self.liste_mit({}, *argumente)
        self.assertEqual(aus.returncode, 0, aus.stderr)
        return json.loads(aus.stdout)

    def test_zustaende_und_kombis(self):
        """Jeder Zustand nennt seine Seite, jede Kombination hat gewählte Zustände."""
        d = self.liste()
        self.assertEqual(d["zustaende"]["urlaub-erweitert"], "urlaub")
        self.assertEqual(d["zustaende"]["einstellungen-aussehen"], "einstellungen")
        self.assertEqual(d["zustaende"]["leiste-passt"], "start")
        self.assertEqual(d["zustaende"]["leer-sync"], "sync")
        namen = {k["name"] for k in d["kombis"]}
        self.assertIn("web-1280-dunkel", namen)
        self.assertTrue(all(k["gewaehlt"] > 0 for k in d["kombis"]))

    def test_fusszeile_eigener_zustand(self):
        """Die Fußzeile steht in keinem Seitenbild mehr (unsichtbar, Platz bleibt), dafür im eigenen Zustand „fusszeile“: in allen Standard-
        Kombinationen (jede Breite, seit 10.12.2026 nur dunkel), in keiner Sonder-, Stil- oder Zusatz-Kombination (Entscheidung des Entwicklers 24.11.2026)."""
        d = self.liste("--nur", " fusszeile$")
        self.assertIn("fusszeile", d["phasen"]["demo"])
        standard = {f"{'web' if breite >= 900 else 'handy'}-{breite}-{farbe}" for breite in (360, 375, 390, 430, 768, 1280, 1920) for farbe in ("dunkel",)}
        self.assertEqual(standard, {k["name"] for k in d["kombis"] if k["gewaehlt"]})
        # Bilder bei 768 px nur im Release-Gate (Verschlankung 25.11.2026; seit 29.11.2026 legt das Gate Referenzen der Gate-Breiten an)
        mjs = pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs").read_text(encoding="utf-8")
        self.assertIn('["fusszeile", "start", "", {kombi: STANDARD_KOMBI, bild: OHNE_TABLET,', mjs)
        self.assertIn('GATE_MIT_BILDERN = ["handy-390", "handy-430", "handy-768", "web-1920"]', mjs)
        referenz = pathlib.Path(pruef_design.HIER, "doku/design/referenz")
        self.assertFalse([p.name for p in referenz.iterdir() if "-768-" in p.name and not p.name.startswith("handy-768-")])

    def test_voll_und_stichprobe(self):
        """--voll <Seiten> (vom Gate): diese Seiten in allen Kombinationen, alle übrigen nur in STICHPROBE; „-“ = keine Seite voll.
        STICHPROBE in pruef_design.py und pruef_design.mjs ist dieselbe."""
        nur_stichprobe = self.liste("--voll", "-")
        self.assertEqual({k["name"] for k in nur_stichprobe["kombis"]}, set(pruef_design.STICHPROBE))
        self.assertTrue(all(k["gewaehlt"] == k["alle"] for k in nur_stichprobe["kombis"]))
        self.assertTrue(next(k for k in nur_stichprobe["kombis"] if k["name"] == "handy-375-dunkel")["rundgang"])
        mit_urlaub = {k["name"]: k for k in self.liste("--voll", "urlaub")["kombis"]}
        self.assertLess(mit_urlaub["handy-768-dunkel"]["gewaehlt"], mit_urlaub["handy-768-dunkel"]["alle"])
        self.assertTrue(mit_urlaub["web-1280-dunkel"]["rundgang"])                 # Rundgang der Seite urlaub
        self.assertEqual(mit_urlaub["web-1280-dunkel"]["gewaehlt"], mit_urlaub["web-1280-dunkel"]["alle"])
        self.assertGreater(len(mit_urlaub), len(nur_stichprobe["kombis"]))

    def test_text_stichprobe(self):
        """Nur Text (--geaendert): die Stichprobe des Gates und dazu die schmalste gemessene Kombination (Handy 375 px mit Schrift 130 %), damit
        ein langer Text auffällt, der dort überläuft. Die Namen gibt es in pruef_design.mjs; das Gate (ohne --stichprobe) bleibt bei STICHPROBE."""
        self.assertEqual(pruef_design.TEXT_STICHPROBE[:len(pruef_design.STICHPROBE)], pruef_design.STICHPROBE)
        self.assertIn("handy-375-schrift130-dunkel", pruef_design.TEXT_STICHPROBE)
        d = self.liste("--voll", "-", pruef_design.STICHPROBE_SCHALTER, ",".join(pruef_design.TEXT_STICHPROBE))
        self.assertEqual({k["name"] for k in d["kombis"]}, set(pruef_design.TEXT_STICHPROBE))
        self.assertTrue(all(k["gewaehlt"] == k["alle"] for k in d["kombis"]))

    def test_zustaende_je_phase_wie_vor_der_teilung(self):
        """Beleg für die Teilung der Zustände auf zustaende/*.mjs (Runde 1.2): je Phase dieselben Namen in derselben Reihenfolge wie vorher.
        Ein neuer oder umbenannter Zustand ändert die Liste mit Absicht: erst hier eintragen (rot), dann in zustaende/."""
        self.assertEqual(self.liste()["phasen"], PHASEN_VOR_DER_TEILUNG)

    def test_zustaende_in_dateien_je_seite(self):
        """Die Zustände stehen in zustaende/<Seitenschlüssel>.mjs, Bausteine in zustaende/gemeinsam.mjs, keiner mehr in pruef_design.mjs."""
        ordner = os.path.join(pruef_design.HIER, "werkzeuge", "pruefen", "zustaende")
        dateien = {os.path.splitext(n)[0] for n in os.listdir(ordner) if n.endswith(".mjs")}
        self.assertIn("gemeinsam", dateien)
        self.assertLessEqual(dateien - {"gemeinsam"}, set(self.liste()["zustaende"].values()))
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            quelle = f.read()
        self.assertNotRegex(quelle, r'\n\s*\["[a-z]+/[a-z-]+", "')
        for datei in dateien - {"gemeinsam"}:                             # eine Datei, die keiner einbindet, liefe still nie
            self.assertRegex(quelle, rf'import \* as {datei}_? from "\./zustaende/{datei}\.mjs";')   # export_: „export“ ist reserviert
        eingebunden = set(re.findall(r'import \* as (\w+) from "\./zustaende/', quelle))
        waechter = re.search(r"const ZUSTAND_DATEIEN = \{([^}]*)\}", quelle)           # sonst prüft der Wächter eine neue Datei nicht
        self.assertIsNotNone(waechter)
        self.assertEqual({e.split(":")[-1].strip() for e in waechter.group(1).split(",")}, eingebunden)

    def test_sync_mit_passwort_legt_stand_selbst_fest(self):
        """Fund 16.12.2026 (leer/sync-passwort-feld-fokus): Mit gesetztem Passwort gleicht der Dienst nach einiger Zeit selbst ab; die Statuszeile
        hinge dann von der Laufzeit ab („Alles auf dem Stand“ statt „Noch nicht synchronisiert“). Ein Zustand mit Vorbedingung PASSWORT legt den
        Sync-Stand darum vor dem Bild selbst fest (SYNC_ALS mit letzter) oder synchronisiert selbst („Jetzt synchronisieren“)."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge", "pruefen", "zustaende", "sync.mjs"), encoding="utf-8") as f:
            quelle = f.read()
        zustaende = re.findall(r'\["(leer/sync[^"]*)", "sync", `([^`]*)`, \{[^}]*vorher: PASSWORT\}\]', quelle)
        self.assertTrue(zustaende)
        offen = [name for name, skript in zustaende if "SYNC_ALS({letzter: null" not in skript and "Jetzt synchronisieren" not in skript]
        self.assertEqual(offen, [])

    def kopie_mit(self, datei, alt, neu):
        """Lädt pruef_design.mjs aus einer Kopie (mit zustaende/), in der zustaende/<datei> alt durch neu ersetzt ist. Rückgabe: Ergebnis von node --liste."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        shutil.copy(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), ordner)
        shutil.copy(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/chrome_schalter.mjs"), ordner)
        shutil.copytree(os.path.join(pruef_design.HIER, "werkzeuge", "pruefen", "zustaende"), os.path.join(ordner, "zustaende"))
        pfad = os.path.join(ordner, "zustaende", datei)
        with open(pfad, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(alt, text)
        _schreiben(pfad, text.replace(alt, neu))
        return subprocess.run([shutil.which("node"), os.path.join(ordner, "pruef_design.mjs"), "--liste"],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def test_waechter_prueft_vorsilbe(self):
        """Der Name eines Zustands beginnt (nach leer/ bzw. rot/) mit dem Seitenschlüssel seiner Datei; sonst bricht der Start ab.
        Ausnahmen nur mit Grund (leiste/passt)."""
        aus = self.kopie_mit("urlaub.mjs", '["urlaub/mit-planung", "urlaub"', '["monat/mit-planung", "urlaub"')
        self.assertNotEqual(aus.returncode, 0)
        self.assertIn("zustaende/urlaub.mjs: monat/mit-planung", aus.stderr)
        aus = self.kopie_mit("urlaub.mjs", '["urlaub/mit-planung", "urlaub"', '["urlaubs/mit-planung", "urlaub"')
        self.assertNotEqual(aus.returncode, 0)
        self.assertEqual(self.kopie_mit("urlaub.mjs", '["urlaub/mit-planung", "urlaub"', '["urlaub-mit-planung", "urlaub"').returncode, 0)

    def test_falsche_auswahl_ohne_chrome_abgelehnt(self):
        """Auch der direkte Aufruf von pruef_design.mjs lehnt ab (Rückgabe 2): einen Rundennamen mit Pfad (die Ablage läge sonst etwa in
        doku/design/referenz) und --ohne-bildbefund mit --erneuern oder --texte-anlegen (beides legt Referenzen an)."""
        for argumente, text in ((["--runde", "../../doku/design/referenz"], "Name der Runde"), (["--runde", ".."], "Name der Runde"),
                                (["--runde", "ä"], "Name der Runde"),
                                (["--ohne-bildbefund", "--texte-anlegen"], "--ohne-bildbefund"), (["--ohne-bildbefund", "--erneuern"], "--ohne-bildbefund")):
            aus = subprocess.run([shutil.which("node"), os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), "--liste", *argumente],
                                 capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(aus.returncode, pruef_design.KONFIG_FEHLER, argumente)
            self.assertIn(text, aus.stderr, argumente)
        self.assertTrue(self.liste("--runde", "2.1-a"))

    def liste_mit(self, umgebung, *argumente):
        """Ruft pruef_design.mjs --liste mit den Umgebungsvariablen umgebung auf (ohne geerbte PRUEF_FARBE, PRUEF_AKZENT, PRUEF_HINTERGRUND).
        Rückgabe: Ergebnis von subprocess.run."""
        env = {k: v for k, v in os.environ.items() if k not in AUSSEHEN_VARIABLEN} | umgebung
        return subprocess.run([shutil.which("node"), os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), "--liste", *argumente],
                              capture_output=True, text=True, encoding="utf-8", timeout=60, env=env)

    def test_aussehen_ab_werk_wie_bisher(self):
        """Ohne PRUEF_FARBE, PRUEF_AKZENT, PRUEF_HINTERGRUND: Dunkel, Blau, Aurora, Namen auf -dunkel, und dieselbe Liste wie mit den Vorgaben
        ausdrücklich gesetzt (das Gate bleibt unverändert)."""
        ohne = self.liste_mit({})
        self.assertEqual(ohne.returncode, 0, ohne.stderr)
        d = json.loads(ohne.stdout)
        self.assertEqual(d["aussehen"], {"farbe": "dunkel", "akzent": "blau", "hintergrund": "aurora"})
        self.assertIn("handy-375-dunkel", {k["name"] for k in d["kombis"]})
        vorgaben = self.liste_mit({"PRUEF_FARBE": "dunkel", "PRUEF_AKZENT": "blau", "PRUEF_HINTERGRUND": "aurora"})
        self.assertEqual(json.loads(vorgaben.stdout), d)

    def test_hell_aus_umgebung(self):
        """PRUEF_FARBE=hell: die gewöhnlichen Kombinationen heißen -hell (keine doppelten Namen) und wählen dieselben Zustände wie in Dunkel,
        auch die des Anmeldedienstes (KOMBI in zustaende/anmeldedienst.mjs und anmeldung.mjs) und STANDARD_KOMBI (Fußzeile)."""
        dunkel = {k["name"]: k["gewaehlt"] for k in json.loads(self.liste_mit({}).stdout)["kombis"]}
        aus = self.liste_mit({"PRUEF_FARBE": "hell", "PRUEF_AKZENT": "violett", "PRUEF_HINTERGRUND": "verlauf"}, *NICHT_STANDARD_SCHALTER)
        self.assertEqual(aus.returncode, 0, aus.stderr)
        d = json.loads(aus.stdout)
        self.assertEqual(d["aussehen"], {"farbe": "hell", "akzent": "violett", "hintergrund": "verlauf"})
        namen = [k["name"] for k in d["kombis"]]
        self.assertEqual(len(namen), len(set(namen)))
        hell = {k["name"]: k["gewaehlt"] for k in d["kombis"]}
        for name in ("handy-375", "web-1280", "handy-390", "web-1920", "handy-375-schrift130"):
            self.assertEqual(hell[f"{name}-hell"], dunkel[f"{name}-dunkel"], name)
            self.assertNotIn(f"{name}-dunkel", hell)
        stichprobe = json.loads(self.liste_mit({"PRUEF_FARBE": "hell"}, *NICHT_STANDARD_SCHALTER, "--voll", "-").stdout)["kombis"]
        self.assertEqual({k["name"] for k in stichprobe}, {"handy-375-hell", "web-1280-hell"})

    def test_aussehen_landet_im_speicher(self):
        """Akzent und Hintergrund aus der Umgebung stehen vor dem ersten Laden in localStorage; ho_hintergrund nur, wenn nicht die Vorgabe
        (sonst wäre der Lauf ab Werk nicht mehr wie bisher)."""
        mjs = pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs").read_text(encoding="utf-8")
        self.assertNotIn('localStorage.setItem("ho_akzent", "blau")', mjs)
        self.assertIn('localStorage.setItem("ho_akzent", "${AKZENT}")', mjs)
        self.assertIn('localStorage.setItem("ho_hintergrund", "${HINTERGRUND}")', mjs)

    def test_aussehen_nur_erlaubte_werte_und_eigene_ablage(self):
        """Werte landen in einem Skript für die Seite: nur dunkel|hell, die 6 Akzente, die 3 Hintergründe. Ein Lauf außerhalb der Vorgaben nur mit
        --ohne-bildbefund und eigener --runde: Namen in Dunkel gleichen den Standard-Kombinationen, er überschriebe sonst Referenzen und die Ablage „letzter“."""
        for umgebung in ({"PRUEF_FARBE": "auto"}, {"PRUEF_AKZENT": 'blau"); alert(1); ("'}, {"PRUEF_HINTERGRUND": "bild"}):
            aus = self.liste_mit(umgebung, *NICHT_STANDARD_SCHALTER)
            self.assertEqual(aus.returncode, pruef_design.KONFIG_FEHLER, umgebung)
            self.assertIn("PRUEF_", aus.stderr, umgebung)
        for umgebung in ({"PRUEF_FARBE": "hell"}, {"PRUEF_AKZENT": "rot"}, {"PRUEF_HINTERGRUND": "uni"}):
            for argumente in ((), ("--ohne-bildbefund",), ("--runde", "hell-1"), ("--ohne-bildbefund", "--runde", "letzter")):
                aus = self.liste_mit(umgebung, *argumente)
                self.assertEqual(aus.returncode, pruef_design.KONFIG_FEHLER, (umgebung, argumente))
                self.assertIn("--ohne-bildbefund", aus.stderr)
            self.assertEqual(self.liste_mit(umgebung, *NICHT_STANDARD_SCHALTER).returncode, 0, umgebung)

    def test_seitenliste_von_pruef_seiten(self):
        """pruef_seiten.mjs nimmt ohne SEITEN die Seitenschlüssel der Design-Prüfung (keine Weiterleitungen wie planung, darstellung)."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_seiten.mjs"), encoding="utf-8") as f:
            quelle = f.read()
        self.assertIn('from "./zustaende/gemeinsam.mjs"', quelle)
        self.assertNotIn("planung", quelle)

    def test_zustaende_der_prognose(self):
        """HO-Spielraum: Prognose mit „Automatisch“ und mit gewählter Kachel „2 Tage“, direkt nach horest/erklaerung."""
        d = self.liste("--kombis", "web-1280-dunkel")
        self.assertEqual(d["zustaende"]["horest-prognose-automatisch"], "horest")
        self.assertEqual(d["zustaende"]["horest-prognose-hand"], "horest")
        i = d["folge"].index("horest/erklaerung")
        self.assertEqual(d["folge"][i + 1:i + 3], ["horest/prognose-automatisch", "horest/prognose-hand"])

    def test_seiten_filtern(self):
        """--seiten wählt weniger Zustände und lässt Kombinationen ohne passenden Zustand weg."""
        d = self.liste("--seiten", "urlaub")
        self.assertTrue(d["kombis"])
        self.assertFalse(any(k["name"].startswith("web-1280-hoehe") for k in d["kombis"]))   # nur „leiste/passt“ (Seite start): entfällt
        voll = {k["name"]: k for k in self.liste()["kombis"]}
        self.assertTrue(all(k["gewaehlt"] < voll[k["name"]]["gewaehlt"] for k in d["kombis"]))

    def test_kombis_waehlen(self):
        """--kombis a,b: nur diese Kombinationen (so verteilt pruef_design.py auf die Teile)."""
        self.assertEqual([k["name"] for k in self.liste("--kombis", "web-1280-dunkel,handy-375-dunkel")["kombis"]], ["handy-375-dunkel", "web-1280-dunkel"])

    def test_bilder_in_zwei_breiten(self):
        """Bilder (Referenz, Text-Abdruck) gibt es für Handy 375 px und Web 1280 px, dunkel (seit 10.12.2026 nur Dunkel). 768 px (Tablet) seit 25.11.2026
        (Verschlankung) ohne Bildvergleich, nur mit den Layout-Regeln (Überlauf, Abschneiden, Abstände)."""
        self.assertEqual(sorted(k["name"] for k in self.liste()["kombis"] if k["bilder"]),
                         ["handy-375-dunkel", "web-1280-dunkel"])
        self.assertIn("handy-768-dunkel", {k["name"] for k in self.liste()["kombis"]})

    def test_design_folgt_der_breite(self):
        """Darstellung nur automatisch (25.11.2026): Jede Kombination hat das Design, das die App bei ihrer Breite selbst wählt (ab 900 px Web,
        weitMq in darstellung.js); keine erzwingt mehr Web am Handy oder Handy am Rechner."""
        for k in self.liste()["kombis"]:
            design, breite = k["name"].split("-")[:2]
            with self.subTest(kombi=k["name"]):
                self.assertEqual(design, "web" if int(breite) >= 900 else "handy")

    def test_keine_stil_kombinationen(self):
        """Nur noch der Stil Glas (25.11.2026, A5): keine Kombination je Stil und kein Zustand, der nur dort lief."""
        d = self.liste()
        self.assertFalse([k["name"] for k in d["kombis"] if "-stil-" in k["name"]])
        self.assertFalse([z for z in d["zustaende"] if z.endswith("-stil") or "-stil-" in z])

    def test_rundgang(self):
        """Den Rundgang fahren nur die Klick-Kombinationen, und nie mit --nur."""
        kombis = {k["name"]: k for k in self.liste()["kombis"]}
        self.assertEqual(sorted(n for n, k in kombis.items() if k["rundgang"]), ["handy-375-dunkel", "web-1280-dunkel"])
        self.assertFalse(any(k["rundgang"] for k in self.liste("--nur", "start")["kombis"]))

    def test_rundgang_seiten_wie_liste(self):
        """RUNDGANG_SEITEN (Schätzung ohne Messung, pruef_design.py) ist die Seitenzahl des vollen Rundgangs: Kommt eine Seite dazu, verschöbe
        sich die Schätzung sonst still."""
        self.assertEqual(pruef_design.RUNDGANG_SEITEN, max(k["rundgang"] for k in self.liste()["kombis"]))

    def test_anmeldedienst_nur_in_zwei_kombinationen(self):
        """Die Zustände des Anmeldedienstes laufen nur bei 375 und 1280 px, dunkel (Schalter kombi; seit 10.12.2026 nur Dunkel), nicht in den übrigen Kombinationen."""
        kombis = [k["name"] for k in self.liste("--seiten", "anmeldedienst")["kombis"]]
        self.assertEqual(sorted(kombis), ["handy-375-dunkel", "web-1280-dunkel"])
        self.assertEqual(self.liste("--seiten", "anmeldedienst")["kombis"][0]["gewaehlt"], len(PHASEN_VOR_DER_TEILUNG["anmeldedienst"]))

    def test_nur_vorlesen(self):
        """Schalter nurVorlesen: Zustände, die nur den Fokus für die Ansage prüfen (Bild wie ein anderer Zustand), laufen nur mit --vorlesen,
        im Design-Lauf gar nicht (kein Bild ohne Wert, keine fehlende Referenz)."""
        nur = {"start/stempel-gehen-fokus", "start/aus-navigation", "tag/eintrag-blatt-tastatur"}
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        self.assertFalse(nur & set(self.liste("--kombis", "web-1280-dunkel")["folge"]))
        self.assertLessEqual(nur, set(self.liste("--kombis", "web-1280-dunkel", "--vorlesen", ordner)["folge"]))

    def test_umgekehrt(self):
        """--umgekehrt: die Zustände jeder Phase in umgekehrter Reihenfolge (ein Zustand, der vom vorigen abhängt, fällt dann auf)."""
        app = lambda folge: [n for n in folge if not n.startswith(("anmeldedienst/", "anmeldung/"))]   # die Phasen des Anmeldedienstes kommen zuletzt
        vor = app(self.liste("--kombis", "web-1280-dunkel")["folge"])
        rueck = app(self.liste("--kombis", "web-1280-dunkel", "--umgekehrt")["folge"])
        self.assertEqual(sorted(vor), sorted(rueck))
        self.assertNotEqual(vor, rueck)
        self.assertEqual(vor[0], "leer/start")                               # Phasen bleiben in ihrer Reihenfolge (leer, Demo, rot)
        self.assertEqual(rueck[-1], "rot/start")
        self.assertEqual(vor.index("start/stempel-gehen-ok") + 1, vor.index("start/frage-verwerfen"))   # Beleg für den vollen Reset nach Gehen

    def test_nur_web_oder_handy(self):
        """Schalter nur: Zustände nur für ein Design laufen in der anderen Kombination gar nicht erst (kein frisch())."""
        web, handy = (self.liste("--kombis", n)["folge"] for n in ("web-1280-dunkel", "handy-375-dunkel"))
        self.assertNotIn("start/menue", web)
        self.assertIn("start/menue", handy)
        self.assertIn("leiste/passt", web)
        self.assertNotIn("leiste/passt", handy)

    def test_ohne_ausnahme(self):
        """--ohne-ausnahme <Muster>: schaltet ERLAUBT-Einträge ab, deren Muster oder Grund passt; passt keiner, bricht es ab (sonst schaltet still nichts ab)."""
        alle = self.liste()["ausnahmen"]
        self.assertEqual(self.liste("--ohne-ausnahme", "Lizenztexte fremder Bausteine")["ausnahmen"], alle - 1)
        self.assertEqual(self.liste("--ohne-ausnahme", "status of 400")["ausnahmen"], alle - 1)
        self.assertEqual(self.liste("--ohne-ausnahme", "Monatsbalken der Jahresübersicht")["ausnahmen"], alle - 1)
        aus = subprocess.run([shutil.which("node"), os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), "--liste", "--ohne-ausnahme", "gibt es nicht"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(aus.returncode, pruef_design.KONFIG_FEHLER)
        self.assertIn("Keine Ausnahme passt", aus.stderr)

    def test_keine_ausnahme_fuer_flackern_der_jahrestabelle(self):
        """Die Jahrestabelle ohne Daten am Handy flackert nicht mehr (Schrift fest vor dem Bild, 19.11.2026: 5 von 5 Läufen unter Last byte-gleich
        ohne die Ausnahme): Ihre Ausnahme ist gestrichen, --ohne-ausnahme findet sie nicht mehr. Sperre gegen ein stilles Zurückkommen:
        Bei einer neuen, begründeten Ausnahme, die leer/jahr im Muster oder Grund nennt, diesen Test anpassen."""
        aus = subprocess.run([shutil.which("node"), os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), "--liste", "--ohne-ausnahme", "leer/jahr"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(aus.returncode, pruef_design.KONFIG_FEHLER)



@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class Aufnahme(unittest.TestCase):
    """Jedes Bild entsteht im fertigen Zustand (Restflackern zweier Gesamtläufe, 19.11.2026): Schriftgrößen fest und zwei Frames abgewartet."""

    def setUp(self):
        """Liest den Quelltext von pruef_design.mjs."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            self.quelle = f.read()

    def funktion(self, kopf):
        """Quelltext einer Funktion oder Hilfe in pruef_design.mjs, vom Kopf bis zur ersten Zeile, die nur „}“ oder „};“ enthält."""
        teil = self.quelle[self.quelle.index(kopf):]
        rumpf = teil[:re.search(r"\n *\};?\n", teil).start()]
        return rumpf + "\n" + self.funktion(KACHEL_MESSEN) if kopf == MESSEN else rumpf   # Bildteil je Kachel (09.12.2026)

    def test_stabilitaetsprobe_zweites_bild_pixelgleich(self):
        """Stabilitätsprobe (Plan Abläufe, Punkt 13): Mit --stabil, --nur oder --erneuern (neue und geänderte Zustände) folgt auf das Bild eines Zustands
        nach NOCHMAL_MS ein zweites; ist es nicht pixelgleich, ist das der Befund „flackert“ (Bild zum Ansehen in doku/design/abweichung)."""
        self.assertRegex(self.quelle, r'const STABIL = hat\("--stabil"\) \|\| !!NUR \|\| !!ERNEUERN;')
        p = self.funktion("async function stabilPruefen(")
        self.assertIn("NOCHMAL_MS", p)
        self.assertIn("=== neu", p)
        self.assertIn("await abweichung(neu, zweites, name)", p)
        self.assertIn("await abweichung(neu, drittes, name)", p)               # ein drittes Bild entscheidet (einmaliger Fehlgriff von Chrome: Hinweis)
        self.assertIn("zweitesBild.push(name)", p)
        self.assertIn('"flackert"', p)
        self.assertIn("abweichungAblegen(", p)
        aufruf = "if (STABIL && neu !== (neu = await stabilPruefen(k, zustand, name, neu, ausschnitt, maske))) textBild = await textLesen(maske);"
        self.assertEqual(self.quelle.count(aufruf), 1)
        self.assertLess(self.quelle.index(aufruf), self.quelle.index("if (ERNEUERN && musterPasst(ERNEUERN, k.name, zustand, name))"))   # auch vor dem Ablegen einer neuen Referenz

    def test_entwickler_nennt_stabilitaetsprobe_vor_dem_gate(self):
        """Das Gate und --geaendert laufen ohne Stabilitätsprobe (sonst doppelte Dauer): ENTWICKLER.md sagt, dass neue Zustände vorher einmal mit --nur laufen."""
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ENTWICKLER.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Neue oder geänderte Zustände laufen vor dem Gate einmal mit `--nur <Muster>`", text)

    def test_stabil_ist_ein_schalter(self):
        """--stabil nimmt pruef_design.py an (kein Wert) und steht in der Anleitung."""
        self.assertIs(pruef_design.SCHALTER["--stabil"], False)
        self.assertIn("--stabil", pruef_design.__doc__)

    def test_wiki_ausschnitt_im_selben_weg(self):
        """Der Wiki-Ausschnitt (WIKI_AUSSCHNITT in wiki_bilder.py) entsteht in aufnehmen() wie jedes Bild: nach __vorBild das Rechteck (__ausschnitt,
        blendet Leisten aus, setzt Markierungen), dann das Bild mit clip, danach alles zurück; nur in den Kombinationen des Wikis, nach der Messung."""
        a = self.funktion("async function aufnehmen(")
        self.assertLess(a.index("__vorBild"), a.index("__ausschnitt("))
        self.assertLess(a.index("__ausschnitt("), a.index("Page.captureScreenshot"))
        self.assertLess(a.index("Page.captureScreenshot"), a.index("__ausschnittEnde"))
        self.assertIn("clip", a)
        z = self.funktion("async function zustand(")
        self.assertLess(z.index("messen(k, name"), z.index("wikiAusschnitt("))
        self.assertIn("WIKI_KOMBIS.includes(k.name)", z)
        self.assertNotIn("wiki", self.funktion("async function messen("))

    def test_wiki_ohne_leisten_und_kleiner(self):
        """Im Wiki-Bild keine untere Navigation, Seitenleiste, obere Symbolleiste, Bänder oder Fußzeile (außer leiste: true); eigene, stärkere
        Kompression; sichtbare Änderung wie bei Seitenbildern (jedes abweichende Feld); zu hohe Ausschnitte sind ein Befund."""
        self.assertIn('FUSSZEILE = "footer.fuss"', self.quelle)
        # .regeln-leiste klebt unten (sticky) und deckte im Wiki-Bild die Wahl „Ab diesem Datum“ ab (Befund 11.12.2026)
        for leiste in ("#nav", "#seite", ".kopfleiste", ".demo-band", ".regeln-leiste", "${FUSSZEILE}"):
            self.assertIn(leiste, re.search(r"WIKI_LEISTEN = `([^`]+)`", self.quelle).group(1))
        qualitaet = int(re.search(r"WIKI_QUALITAET = (\d+)", self.quelle).group(1))
        self.assertLess(qualitaet, int(re.search(r"BILD_QUALITAET = (\d+)", self.quelle).group(1)))
        w = self.funktion("async function wikiAusschnitt(")
        self.assertIn("WIKI_QUALITAET", w)
        self.assertIn("abweichung(alt, neu)", w)
        self.assertIn("WIKI.hoehe", w)
        self.assertIn("hoehe < WIKI.hoehe_min", w)                         # fast leer ist ein Befund (11.12.2026), Wert aus wiki_bilder.py
        self.assertIn("a.leiste", self.funktion("window.__ausschnitt"))

    def test_wiki_ohne_fokusrahmen_und_marke_aussen(self):
        """Prüfbefund 24.11.2026: Überschriften der Einrichtung trugen im Wiki-Bild den Fokusrahmen, die Marke ① deckte den Anfang der Beschriftung.
        __ausschnitt löst den Fokus (außer fokus: true), __ausschnittEnde setzt ihn zurück; die Marke steht links außen und zählt zum Rechteck."""
        a, ende = self.funktion("window.__ausschnitt"), self.funktion("window.__ausschnittEnde")
        self.assertIn("a.fokus", a)
        self.assertIn("blur()", a)
        self.assertIn("__fokusAlt", ende)
        self.assertNotIn("left:-14px", self.quelle)
        self.assertIn("m.firstChild", a)

    def test_wiki_ende_stellt_nachbarn_vor_den_leisten_her(self):
        """Befund 11.12.2026: __ausschnitt blendet erst die Leisten aus und merkt danach den Wert der Nachbarn; #seite und #nav sind oft beides.
        Stellte __ausschnittEnde die Leisten zuerst her, schrieben die Nachbarn danach „hidden“ zurück: Seitenleiste und untere Navigation blieben
        für jedes weitere Wiki-Bild desselben Zustands unsichtbar (leere Bilder mit leiste: true). Darum in umgekehrter Reihenfolge zurück."""
        ende = self.funktion("window.__ausschnittEnde")
        self.assertLess(ende.index("window.__nachbarn ||"), ende.index("window.__ausgeblendet ||"))

    def test_wiki_bild_ohne_maskierte_geraeteversion(self):
        """Restpunkt 02.12.2026: messen() maskiert die Version anderer Geräte als „Prüfung“; das öffentliche Wiki-Bild sync-andere-geraete zeigte
        „Version Prüfung“. __ausschnitt blendet sie über wikiVersionAus aus (Wirkung: WikiRechnen.test_version_*), vor dem Messen des Rechtecks;
        __ausschnittEnde stellt sie über wikiVersionZeigen wieder her."""
        a, ende = self.funktion("window.__ausschnitt"), self.funktion("window.__ausschnittEnde")
        self.assertIn("wikiVersionAus([...document.querySelectorAll(${JSON.stringify(GERAET_VERSION)})], ${JSON.stringify(GERAET_VERSION_VOR)})", a)
        self.assertLess(a.index("wikiVersionAus("), a.index("const kaesten"))             # Rechteck erst nach dem Ausblenden messen
        self.assertIn("wikiVersionZeigen(", ende)
        with open(os.path.join(pruef_design.HIER, "app", "web", "darstellung.js"), encoding="utf-8") as f:
            self.assertIn('`, Version <span class="geraet-version">${esc(versionText(g.app))}</span>`', f.read())   # Wortlaut, den __ausschnitt kürzt

    def test_fusszeile_im_bild_unsichtbar(self):
        """__vorBild blendet die Fußzeile aus (visibility, der Platz bleibt), außer der Ausschnitt zeigt die Leiste selbst; __nachBild zeigt sie wieder."""
        vor = self.funktion("window.__vorBild")
        self.assertIn("FUSSZEILE", vor)
        self.assertIn("visibility", vor)
        self.assertIn("fuss", self.funktion("window.__nachBild"))

    def test_ein_weg_zum_bild(self):
        """Page.captureScreenshot steht nur in aufnehmen(): Auch das Bild eines Befunds ohne Referenz entsteht im fertigen Zustand. Einzige
        Ausnahme glasMessen (Fund G1, 14.12.2026): ein PNG nur zum Messen, nie abgelegt, im Rollstand der Messung (__vorBild rollte auf 0)."""
        self.assertEqual(self.quelle.count("Page.captureScreenshot"), 2)
        self.assertIn("Page.captureScreenshot", self.funktion("async function aufnehmen("))
        self.assertIn('Page.captureScreenshot", {format: "png"}', self.funktion("async function glasMessen("))

    def test_vor_dem_bild_fertig_danach_zurueck(self):
        """aufnehmen() ruft vorher __vorBild (Schrift fest, zwei Frames) und danach __nachBild (Schrift wieder frei für den Rundgang auf derselben Seite)."""
        a = self.funktion("async function aufnehmen(")
        self.assertLess(a.index("__vorBild"), a.index("Page.captureScreenshot"))
        self.assertLess(a.index("Page.captureScreenshot"), a.index("__nachBild"))
        vor = self.funktion("window.__vorBild")
        self.assertIn("fontSize", vor)
        self.assertEqual(vor.count("requestAnimationFrame"), 2)
        self.assertIn("fontSize", self.funktion("window.__nachBild"))

    def test_nachbild_auch_nach_fehler(self):
        """__vorBild hängt weitMq ab: __nachBild (hängt es wieder an) läuft per finally auch, wenn __vorBild, das Warten, die Aufnahme oder __ausschnittEnde scheitert."""
        a = self.funktion("async function aufnehmen(")
        self.assertLess(a.index("try {"), a.index("__vorBild"))
        self.assertIn("try { __ausschnittEnde(); } finally { __nachBild(); }", a)

    def test_breiten_regeln_fest_vor_dem_bild(self):
        """Flackern hilfe/stil-lizenztext bei 768 und 1280 px (Ursache gemessen 24.11.2026): Das Ganzseitenbild (captureBeyondViewport) setzt das
        Fenster bei offenem Blatt kurz auf 1 × 1 px; dabei gilt @media (max-width:699px), die Seitenleiste wird 64 statt 308 px (mit Abmelden 336 px) breit, und je nach
        Zeitpunkt landet das im Bild. __vorBild schreibt alle Werte aus Regeln, die von der Breite abhängen (@media mit Breite, @container), als
        Inline-Werte fest (mit Vorrang der Regel), __nachBild gibt sie in umgekehrter Reihenfolge frei (mehrere Regeln je Element und Eigenschaft)."""
        regeln = self.funktion("const breitenRegeln")
        for teil in ("CSSMediaRule", "/width/.test(r.conditionText)", "CSSContainerRule", "selectorText"):
            self.assertIn(teil, regeln)
        self.assertIn("getPropertyPriority", self.funktion("const breitenWerte"))
        vor, nach = self.funktion("window.__vorBild"), self.funktion("window.__nachBild")
        self.assertIn("breitenWerte()", vor)
        self.assertIn("setProperty(p, wert, vorrang)", vor)
        self.assertLess(vor.index("breitenWerte()"), vor.index("requestAnimationFrame"))
        self.assertIn("__festAlt || []).reverse()", nach)

    def test_design_wechsel_ruht_waehrend_des_bildes(self):
        """Unruhiges Bild hilfe/aufgeklappt bei 1280 px (gemessen 26.11.2026 mit einer Sonde): Das 1 × 1 px des Ganzseitenbilds löst auch die
        Abfrage weitMq (min-width: 900px) der Seite aus, darstellung() setzt data-design auf „handy“ und zurück. Je nach Zeitpunkt lag die
        Handy-Darstellung im Bild. __vorBild nimmt darstellung() darum von weitMq ab, __nachBild hängt sie wieder an (Seiten ohne weitMq bleiben gleich)."""
        vor, nach = self.funktion("window.__vorBild"), self.funktion("window.__nachBild")
        self.assertIn('weitMq.removeEventListener("change", darstellung)', vor)
        self.assertLess(vor.index("removeEventListener"), vor.index("requestAnimationFrame"))
        self.assertIn('weitMq.addEventListener("change", darstellung)', nach)
        self.assertIn("typeof weitMq", vor)
        self.assertIn("typeof weitMq", nach)

    def test_feste_flaechen_bis_seitenende(self):
        """Prüfbefund 24.11.2026: Im Ganzseitenbild endeten Abdunkelung und Unschärfe des Blatts und die Seitenleiste bei Fensterhöhe (~900 px),
        darunter stand die Seite hell. Seit W0 (08.12.2026) entsteht jedes Ganzseitenbild mit dem Fenster auf Seitenhöhe (ganzeSeite): feste
        Flächen reichen damit von selbst bis zum Seitenende, festStrecken entfällt. Das Layout bleibt bei Gerätehöhe: __vorBild(…, ganz) schreibt
        die vh-Werte fest (hoeheFestschreiben), __nachBild setzt sie zurück. Mit Ausschnitt oder sicht nie (Wiki-Bilder unverändert)."""
        vor, nach = self.funktion("window.__vorBild"), self.funktion("window.__nachBild")
        self.assertNotIn("festStrecken", self.quelle)
        self.assertIn("ganz ? hoeheFestschreiben() : []", vor)
        self.assertIn("__vorBild(${!!ausschnitt?.leiste}, ${!ausschnitt && !sicht}, ${maske})", self.funktion("async function aufnehmen("))
        self.assertLess(vor.index("hoeheFestschreiben()"), vor.index("requestAnimationFrame"))
        self.assertIn("__hoeheAlt", nach)

    def test_nur_einmal_auf_ruhe_warten(self):
        """Nach dem Klick-Skript wartet nur messen() auf Ruhe (und meldet „laden“, wenn sie ausbleibt); ein zweites __ruhig am Ende des Skripts
        kostete je Zustand mindestens 120 ms. Ausnahme: Zustände mit Schalter druecke, deren Maustaste nach der Ruhe gedrückt wird (wie bisher)."""
        self.assertIn('${schalter.druecke ? "await __ruhig(); " : ""}return "";', self.funktion("async function zustand("))
        self.assertEqual(self.funktion("async function messen(").splitlines()[2].strip()[:48], "if (!await js(`return await __ruhig();`)) melden")

    def test_erneuern_nur_mit_ruhigem_bild(self):
        """--erneuern legt eine Referenz erst ab, wenn zwei Bilder nacheinander gleich sind (abweichung ohne Befund); bleibt die Seite unruhig
        (am 23.11.2026 eine verschobene Seite hinter einem Popup), ist das ein Befund und nichts wird abgelegt."""
        m = self.quelle[self.quelle.index("async function messen("):]
        teil = m[m.index("if (ERNEUERN && musterPasst(ERNEUERN, k.name, zustand, name))"):m.index("const bezug = BEZUG")]
        self.assertLess(teil.index("await ruhigAufnehmen("), teil.index('melden(k, zustand, "referenz"'))
        self.assertLess(teil.index('melden(k, zustand, "referenz"'), teil.index("referenzSchreiben("))
        r = self.funktion("async function ruhigAufnehmen(")
        self.assertIn("ERNEUERN_VERSUCHE", r)
        self.assertLess(r.index("await vergleichsBild("), r.index("await abweichung(bild, nochmal"))   # dritter Wert: Bildname für die Schwelle (W4)

    def test_port_fehler_eigener_ausgang(self):
        """Startet der Prüf-Dienst nicht, endet der Teil mit PORT_FEHLER (wie in pruef_design.py), damit pruefen() ihn einmal wiederholen kann."""
        self.assertIn(f"PORT_FEHLER = {pruef_design.PORT_FEHLER};", self.quelle)
        self.assertIn("e.message.includes(START_FEHLER) ? PORT_FEHLER : 2", self.quelle)

    def test_abbruchgrund_an_pruef_design_py(self):
        """Bei einem Abbruch schreibt der Teil den Grund in PRUEF_GRUND, damit pruef_design.py ihn in der Gesamtzeile nennt."""
        fang = self.quelle[self.quelle.rindex("} catch (e) {"):self.quelle.rindex("} finally {")]
        self.assertIn("process.env.PRUEF_GRUND", fang)
        self.assertIn("writeFileSync(process.env.PRUEF_GRUND", fang)

    def test_beenden_mit_prozessbaum(self):
        """Unter Windows beendet beenden() den ganzen Prozessbaum (taskkill /T /F): p.kill() traf nur den Chrome-Hauptprozess, seine Helfer hielten
        das Profil, das Löschen scheiterte mit EPERM (45-mal im vollen Lauf 30.11.2026)."""
        b = self.funktion("async function beenden(")
        self.assertIn('"taskkill"', b)
        self.assertIn('"/T", "/F"', b)
        self.assertLess(b.index('"taskkill"'), b.index("p.kill()"))

    def test_dienst_aus_dem_vorrat(self):
        """Ein Dienst der App kommt aus dem Vorrat (VORRAT: Python und App schon geladen), und gleich danach wird der nächste angelegt; der
        Anmeldedienst startet wie bisher. Am Ende des Teils wird der Vorrat beendet (sonst blieben Python-Prozesse übrig)."""
        s = self.funktion("async function dienstStarten(")
        self.assertIn("while (vorrat.length < VORRAT_ZAHL) vorrat.push(vorratAnlegen());", s)   # zwei bereit: unter Last braucht einer ~3 s
        self.assertLess(s.index("vorrat.push(vorratAnlegen())"), s.index("stdin.end("))
        self.assertIn(f'"--dienst", String(PORT), daten, "{pruef_design.VORRAT}"', self.funktion("function vorratAnlegen("))
        self.assertIn("for (const d of vorrat) await dienstBeenden(d);", self.quelle[self.quelle.rindex("} finally {"):])


REFERENZ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "doku", "design", "referenz")


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class TextAbdruck(unittest.TestCase):
    """Sichtbarer Text je Zustand neben dem Bild (Lücke 19.11.2026: eine geänderte Ziffer liegt unter der Bild-Schwelle) und die Prüfung
    „Dezimalpunkt in sichtbarem Text“. Die reinen Funktionen stehen in einem eigenen Block von pruef_design.mjs und laufen hier allein in Node."""

    ANFANG, ENDE = "// ---- Text-Abdruck", "// ---- Ende Text-Abdruck"

    def setUp(self):
        """Liest den Quelltext von pruef_design.mjs."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            self.quelle = f.read()

    def rechnen(self, ausdruck, anfang=ANFANG, ende=ENDE):
        """Wertet ausdruck (JavaScript) mit dem Block anfang bis ende (ohne Angabe: Text-Abdruck) aus pruef_design.mjs aus; der Block darf nichts
        anderes aus der Datei brauchen."""
        block = self.quelle[self.quelle.index(anfang):self.quelle.index(ende)]
        aus = subprocess.run([shutil.which("node"), "-e", f"{block}\nconsole.log(JSON.stringify({ausdruck}));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_normal(self):
        """Leerraum zusammengefasst, leere Zeilen weg; Versionsnummer, IP-Adressen und der Rechnername maskiert (dürfen sich ändern, gehören nicht ins Git)."""
        roh = "  Quote\t 54,46 %\n\n\n Version 20261118.1825 \nServer 192.0.2.20:8793 auf PC-Test-1\u00a0und pc-test-1"
        self.assertEqual(self.rechnen(f"textNormal({json.dumps(roh)}, 'PC-Test-1')"),
                         "Quote 54,46 %\nVersion ‹Version›\nServer ‹IP›:8793 auf ‹Rechner› und ‹Rechner›")
        self.assertEqual(self.rechnen("textNormal('a  b', '')"), "a b")             # ohne Rechnernamen nichts maskiert

    def test_erste_abweichung(self):
        """Die erste abweichende Stelle steht im Ausschnitt, auch nach mehr als 80 gleichen Zeichen; je höchstens 80 Zeichen. Zeilen davor geben die
        Beschriftung (Werte stehen im Text oft in eigener Zeile), Zeilenwechsel erscheinen als „ | “."""
        vorne = "Monat November 2026 " * 6
        alt, neu = self.rechnen(f"ersteAbweichung({json.dumps(vorne + 'HO-Quote 54,48 % bisher' + chr(10) + 'Rest')}, "
                                f"{json.dumps(vorne + 'HO-Quote 54,46 % bisher' + chr(10) + 'Rest')})")
        self.assertIn("54,48 %", alt)
        self.assertIn("54,46 %", neu)
        self.assertLessEqual(max(len(alt), len(neu)), 80)
        self.assertEqual(self.rechnen("ersteAbweichung('Woche' + String.fromCharCode(10) + 'Ist' + String.fromCharCode(10) + '00:00', "
                                      "'Woche' + String.fromCharCode(10) + 'Ist' + String.fromCharCode(10) + '99:99')"), ["Woche | Ist | 00:00", "Woche | Ist | 99:99"])
        self.assertEqual(self.rechnen("ersteAbweichung('Tag', 'Tage')"), ["Tag", "Tage"])    # nur angehängt: Stelle am Ende

    def test_dezimalpunkt(self):
        """Zahl.Zahl vor einer deutschen Einheit ist ein Befund; Komma, Versionsnummer, Datum und Uhrzeit nicht."""
        treffer = ["Automatisch (2.5 Tage Dienststelle)", "Quote 54.46 %", "Quote 54.46%", "noch 1.5 Std. offen", "3.25 h", "0.5 Tag",
                   "an 2.5 Tagen", "2.5 Stunden", "1.5 Wochen", "12.5 MB", "10.5 Arbeitstage", "2.5 Gleittage", "2.5 Bürotage", "62.5 %-Grenze",
                   "0.5h", "1.5 Min.", "30.5 Minuten", "512.5 KB"]
        for text in treffer:
            self.assertEqual(len(self.rechnen(f"dezimalpunkte({json.dumps(text)})")), 1, text)
        ohne = ["Automatisch (2,5 Tage Büro)", "Version 20261118.1825", "Version 20261118.1825 h", "Letzte Sicherung am 18.11.2026, vor 29 Tagen",
                "3 Arbeitstage ohne Eintrag (seit 12.11.).", "am 18.11. 2 Tage", "18.11.2026 10:30 h", "2.5 Tasten", "54,46 %", "Seite 1.2 hilft",
                "um 08.30 Uhr", "seit 18.11.", "2.5 Minus", "1.5 Dienstplan"]
        for text in ohne:
            self.assertEqual(self.rechnen(f"dezimalpunkte({json.dumps(text)})"), [], text)
        self.assertIn("2.5 Tage", self.rechnen("dezimalpunkte('Annahme: 7 Wochen Rest, 2.5 Tage Dienststelle pro Woche')")[0])

    def test_doppelte_satzzeichen(self):
        """Doppelte Satzzeichen im sichtbaren Text sind ein Befund (Auftrag des Entwicklers 24.11.2026, Fall „bis 31.03..“): zwei Punkte, zwei
        Kommas, Komma oder Doppelpunkt vor einem Punkt, Leerzeichen vor einem Satzzeichen. Datum mit Komma danach, Auslassungspunkte, „z. B.“, Uhrzeit
        und Dateiendungen nicht."""
        treffer = ["gilt bis 31.03.. danach", "Urlaub,, Gleittage", "Ende,.", "Hinweis:.", "Rest ; weiter", "Fertig .", "Tag , Woche", "Wirklich ?",
                   "Achtung!!", "Wie??"]
        for text in treffer:
            self.assertEqual(len(self.rechnen(f"doppelteSatzzeichen({json.dumps(text)})")), 1, text)
        ohne = ["gilt bis 30.06., danach", "Lädt …", "Lädt...", "z. B. ohne", "um 10:30 Uhr", "Datei .json wählen", "Inc., Scriptics", "i.e., \"Copyright\"",
                "Seite 1 / 2", "KW 36 · 01.09.", "Ende."]
        for text in ohne:
            self.assertEqual(self.rechnen(f"doppelteSatzzeichen({json.dumps(text)})"), [], text)
        self.assertIn("31.03..", self.rechnen("doppelteSatzzeichen('Konto aus 2025 gilt bis 31.03.. danach verfällt es')")[0])
        self.assertIn("doppelteSatzzeichen(text)", self.funktion("async function messen("))   # in jedem gemessenen Zustand

    def funktion(self, kopf):
        """Quelltext einer Funktion in pruef_design.mjs, vom Kopf bis zur ersten Zeile, die nur „}“ enthält."""
        teil = self.quelle[self.quelle.index(kopf):]
        rumpf = teil[:re.search(r"\n\}\n", teil).start()]
        return rumpf + "\n" + self.funktion(KACHEL_MESSEN) if kopf == MESSEN else rumpf   # Bildteil je Kachel (09.12.2026)

    def test_fehlende_text_referenz_nicht_still(self):
        """Fehlt die Text-Datei zu einer Bild-Referenz, legt der Lauf sie nur mit --texte-anlegen an (und nur bei pixelgleichem Bild);
        sonst nennt er sie am Ende, und der Lauf endet nicht mit „0 Befunde“ (Rückgabe 1)."""
        v = self.funktion("function textVergleichen(")
        self.assertIn("TEXTE_ANLEGEN && bildGleich", v)
        self.assertIn("textFehlt.push", v)
        self.assertIn("Text-Referenz fehlt (", self.quelle)
        self.assertRegex(self.quelle, r"code = .*textFehlt\.length")
        self.assertRegex(self.quelle, r"if \(!gruppen\.size && !textFehlt\.length\) console\.log\(\"0 Befunde\"\)")

    def test_bild_und_text_zusammen(self):
        """Ohne Bild-Referenz oder mit --erneuern entstehen Bild und Text zusammen; verglichen wird der Text jedes Bild-Zustands."""
        m = self.funktion("async function messen(")
        self.assertIn("referenzSchreiben(name, neu, textBild)", m)
        self.assertRegex(self.funktion("function referenzSchreiben("), r"writeFileSync\(new URL\(name, REFERENZ\), .*\n.*writeFileSync\(textRef\(name\), text\)")
        self.assertIn("textVergleichen(k, zustand, name, textBild, ", m)
        self.assertIn("dezimalpunkte(text)", m)                           # Dezimalpunkt in jedem gemessenen Zustand, auch ohne Bild

    def test_text_aus_dem_moment_des_bildes(self):
        """Der Text zum Bild wird direkt nach jeder Aufnahme neu gelesen, auch nach dem zweiten Versuch: Sonst stammt er unter Last aus einem
        früheren Moment (Flackern ohne Wiederholung; mit --texte-anlegen ein alter Text neben einem pixelgleichen Bild)."""
        m = self.funktion("async function messen(")
        self.assertEqual(len(re.findall(r"neu = await vergleichsBild\(ausschnitt, (?:name|dateiName\(k, zustand\)), maske\)[,;] textBild = await textLesen\(maske\)", m)), 2)
        self.assertEqual(m.count("vergleichsBild("), 2)                   # keine Aufnahme ohne Text danach

    def test_referenz_nie_still_angelegt(self):
        """Eine Bild-Referenz entsteht nur mit passendem --erneuern. Fehlt sie sonst, ist das ein Befund „Referenz fehlt“ (mit Bild in
        doku/design/abweichung), mit --ohne-bildbefund nur gezählt; früher legte jeder Lauf sie still an (Rückgabe 0)."""
        m = self.funktion("async function messen(")
        self.assertEqual(m.count("referenzSchreiben("), 1)
        self.assertIn("if (ERNEUERN && musterPasst(ERNEUERN, k.name, zustand, name)) {", m)
        self.assertNotIn("!existsSync(ref) ||", m)
        f = self.funktion("function referenzFehlt(")
        self.assertIn('"Referenz fehlt', f)
        self.assertIn("OHNE_BILDBEFUND", f)

    def test_ohne_bildbefund_und_bezug(self):
        """--ohne-bildbefund: Abweichungen gegen doku/design/referenz (Bild und Text) sind kein Befund, ihre Zahl steht getrennt am Ende.
        --bezug <ordner>: jede Abweichung gegen diesen Stand ist ein Befund bild-runde bzw. text-runde. Jedes Bild mit Text landet in RUNDE."""
        m = self.funktion("async function messen(")
        self.assertIn("rundeAblegen(name, neu, textBild)", m)
        self.assertIn("rundeVergleichen(k, zustand, name, neu, textBild, ", m)
        r = self.funktion("function rundeVergleichen(")
        self.assertIn('"bild-runde"', r)
        self.assertIn('"text-runde"', r)
        self.assertIn("OHNE_BILDBEFUND", self.funktion("function textVergleichen("))
        self.assertIn("Gegen doku/design/referenz abweichend, ohne Befund (--ohne-bildbefund)", self.quelle)

    def test_bezug_fehlt_ist_befund(self):
        """Fehlt im Bezug das Bild oder nur der Text, ist das ein Befund bild-runde bzw. text-runde „fehlt im Bezug“ (Bild in doku/design/abweichung),
        nicht nur eine Infozeile: Sonst rutscht ein neuer Zustand am Gate vorbei."""
        self.assertIn("if (bezug) rundeVergleichen(k, zustand, name, neu, textBild, ", self.funktion("async function messen("))
        r = self.funktion("function rundeVergleichen(")
        self.assertRegex(r, r'"bild-runde", [^\n]*IM_BEZUG_FEHLT')
        self.assertRegex(r, r'"text-runde", IM_BEZUG_FEHLT')
        self.assertIn("abweichungAblegen(name, neu)", r)
        self.assertIn('IM_BEZUG_FEHLT = "fehlt im Bezug"', self.quelle)
        self.assertNotIn("ohneBezug", self.quelle)

    def test_bezug_bild_fehlt_in_diesem_lauf(self):
        """Ein Bild, das nur im Bezug liegt (Zustand verschwunden oder „entfaellt“), ist ein Befund bild-runde „fehlt in diesem Lauf“; nur ungefiltert
        (ohne --nur, --seiten) und je Teil nur für seine Kombinationen (Teile laufen parallel), Text-Dateien zählen nicht."""
        anfang, ende = "// ---- Bezug-Vergleich", "// ---- Ende Bezug-Vergleich"
        bezug = ["handy-375-dunkel--krank.jpg", "handy-375-dunkel--krank.txt", "handy-375-dunkel--alt.jpg", "web-1280-dunkel--alt.jpg",
                 "handy-375-dunkel-x--alt.jpg"]
        self.assertEqual(self.rechnen(f"fehltImLauf({json.dumps(bezug)}, new Set(['handy-375-dunkel--krank.jpg']), ['handy-375-dunkel'])",
                                      anfang, ende), ["handy-375-dunkel--alt.jpg"])
        self.assertEqual(self.rechnen("fehltImLauf([], new Set(), ['a'])", anfang, ende), [])
        self.assertRegex(self.quelle, r"if \(BEZUG && !NUR && !SEITEN_WAHL && !VOLL\)[^\n]*\n[^\n]*fehltImLauf\(")
        self.assertIn('"fehlt in diesem Lauf"', self.quelle)

    def test_bild_zu_befund_der_runde(self):
        """Die Zeile „Bild:“ eines Befunds *-runde nennt die Ablage dieses Laufs oder den Bezug, nicht doku/design/referenz (dort ist der Maßstab
        mit --ohne-bildbefund gerade ein anderer)."""
        f = self.funktion("function bildZuBefund(")
        self.assertIn('art.endsWith("-runde")', f)
        self.assertIn("RUNDE", f)
        self.assertIn("BEZUG", f)
        self.assertIn("bildZuBefund(", self.quelle[self.quelle.index("${gruppen.size} Befunde:"):])

    def test_geaenderte_bilder_gesammelt(self):
        """Jedes Bild, das gegen doku/design/referenz abweicht oder keine hat, kommt in die Liste geaendert, unabhängig von ERLAUBT und
        --ohne-bildbefund (die Liste ist für das Ansehen, nicht für Befunde); der Teil übergibt sie in der Ablage der Runde."""
        self.assertIn("if (!alte[0] || v) geaendert.push(name);", self.funktion("async function messen("))
        self.assertIn("geaendert-teil-${TEIL}.txt", self.quelle)

    def test_unter_der_schwelle_gemeldet(self):
        """Ein Bild unter der Schwelle, aber nicht pixelgleich, steht in einer eigenen Zeile am Ende (kein Befund)."""
        self.assertIn("unterSchwelle.push(name)", self.funktion("async function messen("))
        self.assertIn("Unter der Schwelle, aber nicht pixelgleich (", self.quelle)

    def test_neustart_erst_ohne_seite_der_app(self):
        """Vor dem Neustart des Dienstes verlässt Chrome die Seite der App (sonst lädt sie das Symbol icon.svg vom gerade beendeten Dienst:
        ERR_CONNECTION_REFUSED, 19.11.2026 unter Volllast), danach öffnet es wieder eine Adresse der App (Speicher und Cookie gehören zu ihr)."""
        d = self.funktion("async function dienstNeu(")
        self.assertIn('const seiteVerlassen = () => cdp("Page.navigate", {url: "about:blank"});', self.quelle)
        self.assertLess(d.index("seiteVerlassen("), d.index("dienstBeenden("))
        self.assertLess(d.index("dienstStarten("), d.index("oeffnen("))

    def test_chrome_waehlt_seinen_anschluss_selbst(self):
        """Chrome bekommt Anschluss 0 und nennt seinen Anschluss in DevToolsActivePort im eigenen Profil (22.11.2026: Mit einem Zufallsport
        liefen die Hilfen in einem Chrome doppelt, „Identifier 'ZAHL' has already been declared“, vermutlich ein zweiter Treiber am selben Anschluss)."""
        self.assertIn("chromeSchalter(PROFIL", self.quelle)
        self.assertIn("--remote-debugging-port=", pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/chrome_schalter.mjs").read_text(encoding="utf-8"))
        self.assertIn('join(PROFIL, "DevToolsActivePort")', self.funktion("async function verbinden("))
        self.assertNotRegex(self.quelle, r"CPORT = [^\n]*Math\.random")

    def test_chrome_hat_maus_wie_am_rechner(self):
        """Chrome ohne Fenster meldet weder (hover:hover) noch (pointer:fine); dann griffe am Rechner keine Regel für Maus und Zeiger
        (Pfeile zum Anordnen blieben sichtbar, Prüfbefund 10.12.2026). Die Web-Kombinationen messen wie mit Maus, Handy schaltet Touch selbst um."""
        self.assertIn('const MAUS = "--blink-settings=primaryPointerType=4,primaryHoverType=2,availablePointerTypes=4,availableHoverTypes=2";', self.quelle)
        self.assertRegex(self.quelle, r"chromeSchalter\(PROFIL, \[[^\]]*MAUS\]")

    def test_wiki_ausschnitt_ohne_flaeche_meldet(self):
        """Ziel im zugeklappten <details> (GitHub unter „Anderen Speicherort einrichten“ seit U10): klare Meldung statt 60 s Warten auf
        Page.captureScreenshot (Prüfbefund 10.12.2026, leer/sync-webapp-github); der Zustand klappt den Aufklapper selbst auf."""
        self.assertIn('throw new Error("Wiki-Ausschnitt ohne Fläche (zugeklappt?): " + a.element)', self.quelle)
        sync = pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/zustaende/sync.mjs").read_text(encoding="utf-8")
        zustand = sync[sync.index('["leer/sync-webapp-github"'):]
        self.assertLess(zustand.index('document.querySelector("#sync-andere").open = true'), zustand.index('__f("#sync-gh-repo"'))

    def test_wiederholung_nur_bei_puffer_fehler(self):
        """Ein Zustand läuft nur dann noch einmal, wenn Chrome in ihm net::ERR_NO_BUFFER_SPACE meldet (Windows, WSAENOBUFS);
        jede andere Meldung, auch „Failed to fetch“ allein oder dieselbe Meldung eines anderen Zustands, bleibt ein Befund."""
        anfang, ende = "// ---- Pufferfehler", "// ---- Ende Pufferfehler"
        fehler = "Failed to load resource: net::ERR_NO_BUFFER_SPACE http://127.0.0.1:1/api/woche/2026/47"
        self.assertTrue(self.rechnen(f"pufferFehler([['k z', 'x'], ['k z', {json.dumps(fehler)}]], 'k z')", anfang, ende))
        self.assertFalse(self.rechnen(f"pufferFehler([['k y', {json.dumps(fehler)}]], 'k z')", anfang, ende))
        self.assertFalse(self.rechnen("pufferFehler([['k z', 'TypeError: Failed to fetch']], 'k z')", anfang, ende))
        self.assertFalse(self.rechnen("pufferFehler([], 'k z')", anfang, ende))
        z = self.funktion("async function zustandMitWiederholung(")
        self.assertIn("pufferFehler(", z)
        self.assertIn("PUFFER_VERSUCHE", z)
        self.assertIn("Wiederholt wegen ${PUFFER_FEHLER}", self.quelle)

    def test_nachaufnahme_nur_bei_bild_gegen_die_referenz(self):
        """Raster-Zeitpunkt (22.11.2026): Chrome rastert Ebenen mit halben Pixeln (Karten mit backdrop-filter) erst vorläufig, nach 0,3–1,1 s endgültig;
        das Bild hängt an der Zeit bis zur Aufnahme. Neu aufgenommen wird nur, wenn ein Versuch allein wegen des Bildes gegen die Referenz rot ist
        (dazu höchstens dasselbe Bild gegen den Bezug), nie bei Text, Messung, Konsole, fehlender Referenz oder nur gegen den Bezug."""
        anfang, ende = "// ---- Raster-Zeitpunkt", "// ---- Ende Raster-Zeitpunkt"
        bild = {"art": "bild", "text": "weicht von der Referenz ab: 0.2 %"}
        runde = {"art": "bild-runde", "text": "weicht vom Bezug ab: 0.2 %"}
        fall = lambda befunde, konsole=(): self.rechnen(f"nurBildKippt({json.dumps(befunde)}, {json.dumps(list(konsole))})", anfang, ende)
        self.assertTrue(fall([bild]))
        self.assertTrue(fall([bild, runde]))
        self.assertFalse(fall([]))
        self.assertFalse(fall([runde]))
        self.assertFalse(fall([{"art": "bild", "text": "Referenz fehlt (nach dem Ansehen anlegen mit --erneuern <Muster>)"}]))
        self.assertFalse(fall([bild, {"art": "text", "text": "weicht von der Referenz ab: „a“ → „b“"}]))
        self.assertFalse(fall([bild, {"art": "kontrast", "text": "x"}]))
        self.assertFalse(fall([bild], [["k z", "TypeError"]]))
        # Referenzen liegen teils auf dem frühen, teils auf dem späten Raster (gemessen 22.11.2026): nach dem ersten Versuch einer mit Warten
        # (spät; CPU-Drossel 4 gab dasselbe späte Bild und kam darum nicht dazu) und einer ohne (früh), höchstens 4 Versuche
        self.assertEqual(self.rechnen("RASTER_WARTEN", anfang, ende), [0, 1500, 0, 1500])

    # Testbilder für den Feld-Vergleich (JavaScript, 64 × 32 Pixel RGBA): dunkler Grund, heller „Text“ aus senkrechten Strichen (oben),
    # ein Knopf in Akzentfarbe (unten). rauschen(p) legt darüber, was JPEG zwischen zwei Aufnahmen desselben Stands höchstens ändert
    # (gemessen 25.11.2026): je 8-px-Feld ein Muster ohne Mittel mit Spitze 39, ein Helligkeitsmittel von ±3 und eine Farbverschiebung (Rot +3, Blau -3).
    # Grund und Farben so gewählt, dass nichts an 0 oder 255 abgeschnitten wird (sonst verschöbe das Muster das Mittel).
    BILDER = """
const B = 64, H = 32, GRUND = [40, 44, 52], TEXT = [210, 212, 216], AKZENT = [50, 111, 200];
const bild = f => { const p = new Uint8ClampedArray(B * H * 4); for (let y = 0; y < H; y++) for (let x = 0; x < B; x++) p.set([...f(x, y), 255], (y * B + x) * 4); return p; };
const istText = (x, y) => y >= 4 && y < 14 && x >= 4 && x < 60 && x % 4 < 2;
const istKnopf = (x, y, dx) => y >= 18 && y < 30 && x >= 10 + dx && x < 50 + dx;
const seite = ({dx = 0, text = TEXT, akzent = AKZENT} = {}) => bild((x, y) => istText(x, y) ? text : istKnopf(x, y, dx) ? akzent : GRUND);
const plus = (farbe, d) => farbe.map((w, i) => w + d[i]);
const rauschen = p => { const q = Uint8ClampedArray.from(p); for (let y = 0; y < H; y++) for (let x = 0; x < B; x++) {
  const feld = (Math.floor(y / 8) + Math.floor(x / 8)) % 2 ? 3 : -3, muster = (x + y) % 2 ? 39 : -39, i = (y * B + x) * 4;
  for (let k = 0; k < 3; k++) q[i + k] = p[i + k] + feld + muster + (k === 0 ? 3 : k === 2 ? -3 : 0); } return q; };
const vergleich = (a, b) => feldVergleich(a, b, B, H).felder;
"""

    def felder(self, ausdruck):
        """Zahl der abweichenden Felder, die feldVergleich für ausdruck (JavaScript mit den Testbildern aus BILDER) liefert."""
        return self.rechnen(f"(() => {{ {self.BILDER} return {ausdruck}; }})()", "// ---- Feld-Vergleich", "// ---- Ende Feld-Vergleich")

    def test_jpeg_rauschen_ist_keine_abweichung(self):
        """Befund 24.11.2026: JPEG-Rauschen (Fußzeile, Hilfe aufgeklappt) wurde als Abweichung gemeldet. Das gemessene Rauschen zweier Aufnahmen
        desselben Stands (Spitze 39, Feldmittel Helligkeit und Farbe bis 3) ergibt kein abweichendes Feld, gleiche Bilder erst recht nicht."""
        self.assertEqual(self.felder("vergleich(seite(), seite())"), 0)
        self.assertEqual(self.felder("vergleich(seite(), rauschen(seite()))"), 0)
        self.assertEqual(self.felder("vergleich(rauschen(seite()), seite())"), 0)
        self.assertIn("feldVergleich(pix(x), pix(y), w, h)", self.quelle[self.quelle.index("window.__bild = "):])

    def test_echte_jpeg_rauschpaare(self):
        """Ausschnitte aus Bildpaaren zweier Läufe desselben Stands (tests/bildrauschen.json, je 32 × 32 Pixel RGB an der Stelle mit dem
        stärksten Rauschen: Helligkeit, Farbe, Spitze; Seiten mit Qualität 55 und Wiki-Ausschnitte mit 40, dunkel, hell und Stile): kein Feld weicht ab."""
        with open(os.path.join(os.path.dirname(__file__), "bildrauschen.json"), encoding="utf-8") as f:
            paare = json.load(f)
        self.assertGreaterEqual(len(paare), 6)
        roh = "s => { const r = Uint8Array.from(atob(s), c => c.charCodeAt(0)), p = new Uint8ClampedArray(r.length / 3 * 4); "               "for (let i = 0; i < r.length / 3; i++) p.set([r[3 * i], r[3 * i + 1], r[3 * i + 2], 255], 4 * i); return p; }"
        for name, (b, h, a, n) in paare.items():
            with self.subTest(name):
                self.assertEqual(self.felder(f"feldVergleich(({roh})({json.dumps(a)}), ({roh})({json.dumps(n)}), {b}, {h}).felder"), 0)

    def test_leise_aenderungen_sind_abweichungen(self):
        """Lücke der Regel vom 24.11.2026 (Spitze über 50 oder Mittel über 48): Textfarbe um 30 je Kanal, ein Knopf 1 px verschoben und eine
        minimal andere Akzentfarbe fielen nicht auf. Alle sind jetzt Abweichungen, auch unter dem gemessenen JPEG-Rauschen."""
        faelle = {"Textfarbe -30": "seite({text: plus(TEXT, [-30, -30, -30])})", "Textfarbe +30 (hell)": "seite({text: plus(TEXT, [30, 30, 30])})",
                  "Knopf 1 px rechts": "seite({dx: 1})", "Knopf 1 px links": "seite({dx: -1})",
                  "Akzent Rot +12": "seite({akzent: plus(AKZENT, [12, 0, 0])})", "Akzent Blau -12": "seite({akzent: plus(AKZENT, [0, 0, -12])})",
                  "Abdunklung": "bild((x, y) => plus(istText(x, y) ? TEXT : istKnopf(x, y, 0) ? AKZENT : GRUND, [-8, -8, -8]))"}
        for name, neu in faelle.items():
            with self.subTest(name):
                self.assertGreater(self.felder(f"vergleich(seite(), {neu})"), 0)
                self.assertGreater(self.felder(f"vergleich(rauschen(seite()), {neu})"), 0)

    def test_gate_vergleich_strenger(self):
        """W4 (Debugging 29.11.2026): Bilder der Gate-Breiten vergleicht die Prüfung mit GATE_SCHWELLE. Eine flächige Abdunklung um 6 gegen einen
        Rest von +2 in Gegenrichtung (netto 4) ist dort eine Abweichung, mit der gewöhnlichen Schwelle (375 und 1280 px, alte Referenzen) bleibt sie
        unter der Schwelle (bekannte Lücke dort)."""
        netto = "bild((x, y) => plus(istText(x, y) ? TEXT : istKnopf(x, y, 0) ? AKZENT : GRUND, [-4, -4, -4]))"
        self.assertGreater(self.felder(f"feldVergleich(seite(), {netto}, B, H, GATE_SCHWELLE).felder"), 0)
        self.assertEqual(self.felder(f"feldVergleich(seite(), {netto}, B, H).felder"), 0)

    def test_gate_vergleich_laesst_rest_durch(self):
        """Auch streng ist ein flächiger Rest von 2 (Helligkeit und Farbe) keine Abweichung: Schwelle mindestens 1 über dem gemessenen Rauschen
        der Aufnahme ohne captureBeyondViewport (Messung 30.11.2026: 0, byte-gleich; mit captureBeyondViewport bis 2,83)."""
        rest = "bild((x, y) => plus(istText(x, y) ? TEXT : istKnopf(x, y, 0) ? AKZENT : GRUND, [4, 2, 0]))"
        self.assertEqual(self.felder(f"feldVergleich(seite(), {rest}, B, H, GATE_SCHWELLE).felder"), 0)
        self.assertEqual(self.rechnen("[GATE_SCHWELLE.hell, GATE_SCHWELLE.farbe, SCHWELLE.hell, SCHWELLE.farbe]", "// ---- Feld-Vergleich", "// ---- Ende Feld-Vergleich"), [3, 3, 4, 4])

    def test_gate_vergleich_im_browser(self):
        """__bild nimmt die Schwelle als drittes Argument und gibt sie an feldVergleich weiter; abweichung() wählt sie nach dem Bildnamen."""
        bild = self.quelle[self.quelle.index("window.__bild = "):]
        self.assertIn("window.__bild = async (a, b, schwelle) =>", bild)
        self.assertIn("SCHWELLE = schwelle || ${JSON.stringify(SCHWELLE)}", bild)
        self.assertIn("schwelleFuer(name)", self.quelle[self.quelle.index("async function abweichung("):])

    def test_struktur_bei_gleichem_mittel(self):
        """Eine Änderung im Feld, die sein Mittel kaum verschiebt (Striche innerhalb jedes Felds versetzt, gleiche Menge Schrift: wie eine andere Ziffer gleicher Breite),
        fällt über Spitze und Betragsmittel der Helligkeit auf."""
        versetzt = "bild((x, y) => istKnopf(x, y, 0) ? AKZENT : y >= 4 && y < 14 && x >= 4 && x < 60 && (x + 2) % 4 < 2 ? TEXT : GRUND)"
        self.assertGreater(self.felder(f"vergleich(seite(), {versetzt})"), 0)

    def test_jedes_abweichende_feld_zaehlt(self):
        """Ein Bild weicht ab, sobald ein Feld abweicht oder sich die Maße ändern. Früher erst ab einem Anteil oder 16 Feldern, weil JPEG-Rauschen
        einzelne Felder traf; das tut der Feld-Vergleich nicht mehr (25.11.2026: 313 Bildpaare ohne echte Änderung, kein Feld). Kleiner Text 30 heller auf der
        Hilfe (1280 px, hell) ergab nur 1 Feld, auf einer hohen Seite (1280 px, 33 440 Felder) ist das 0,003 % der Fläche."""
        anders = lambda felder, masse=(1280, 900, 1280, 900): self.rechnen(
            f"bildAnders({{anteil: {felder} / 33440, felder: {felder}, masse: {list(masse)}}})", "// ---- Feld-Vergleich", "// ---- Ende Feld-Vergleich")
        self.assertTrue(anders(1))
        self.assertTrue(anders(26))
        self.assertFalse(anders(0))
        self.assertFalse(anders(0, (1280, 900, 1280, 902)))
        self.assertTrue(anders(0, (1280, 900, 1280, 903)))
        self.assertTrue(anders(0, (1280, 900, 768, 900)))
        self.assertIn("bildAnders(v)", self.funktion("async function abweichung("))
        self.assertNotIn("TOLERANZ", self.quelle)

    def test_gequetschter_text(self):
        """Befund 22.11.2026: Ein Entwurf der Sync-Karte zeigte bei 375 px Text Buchstabe für Buchstabe untereinander (ein langer Knopf in der Zeile
        drückte die Textspalte auf wenige Pixel), die Prüfung meldete 0 Befunde. Gequetscht ist längerer Text (ab 4 Wörtern oder mehr als 20 Zeichen),
        der schmaler als etwa drei Zeichen ist oder mehr Zeilen als Wörter + 1 hat. Kurze Etiketten, Zahlen und Zeichen ohne Buchstaben nie."""
        anfang, ende = "// ---- Quetsch-Messung", "// ---- Ende Quetsch-Messung"
        fall = lambda text, breite, zeilen: self.rechnen(f"gequetscht({json.dumps(text)}, {breite}, {zeilen})", anfang, ende)
        satz = "Dieses Gerät gleicht mit dem eigenen Server ab."
        self.assertTrue(fall(satz, 9, len(satz)))                  # Buchstabe für Buchstabe: 9 px breit, eine Zeile je Zeichen
        self.assertTrue(fall(satz, 40, 3))                         # schmaler als drei Zeichen
        self.assertTrue(fall(satz, 60, 12))                        # breiter, aber mehr Zeilen als Wörter + 1 (8 Wörter)
        self.assertFalse(fall(satz, 60, 9))                        # ein Wort je Zeile: eng, aber lesbar
        self.assertFalse(fall(satz, 300, 2))
        self.assertTrue(fall("Synchronisierungseinstellungen", 30, 6))   # ein langes Wort (> 20 Zeichen) zählt auch
        self.assertFalse(fall("Kurz und gut", 20, 4))             # kurzes Etikett (3 Wörter, 12 Zeichen) darf schmal sein
        self.assertFalse(fall("1.234.567.890,12 € 99 %", 10, 20))  # Zahlen ohne Buchstaben
        self.assertFalse(fall("", 0, 0))
        # In der Seite: gleiche Funktion, ohne aria-hidden und Bildschirmleser-Text; messen() meldet jeden Fund
        hilfe = self.quelle[self.quelle.index("window.__quetsch"):]
        self.assertIn("gequetscht(", hilfe[:hilfe.index("\n  window.")])
        self.assertIn("aria-hidden", hilfe[:hilfe.index("\n  window.")])
        self.assertIn("${gequetscht}", self.quelle)
        self.assertIn("__quetsch()", self.funktion("async function messen("))
        self.assertIn("Text auf wenige Zeichen je Zeile gequetscht", self.quelle)

    def test_umbruch_in_zahl_mit_einheit(self):
        """Entscheidung des Entwicklers 24.11.2026: Zahl und Einheit oder ein Wertpaar nie über einen Zeilenumbruch getrennt („26 von“ / „39“,
        „80-%-“ / „Grenze“, „08:00“ / „Std.“), in allen Breiten. untrennbar() findet die Stellen im Text eines Blocks, umbruchStelle() sieht an den
        Zeichenkästen, ob eine davon über zwei Zeilen steht. Gleiche Zeile: die Mitte des einen Zeichens liegt in der Höhe des anderen (große Zahl,
        kleine Einheit auf derselben Grundlinie)."""
        anfang, ende = "// ---- Umbruch-Messung", "// ---- Ende Umbruch-Messung"
        stellen = lambda text: [text[a:b] for a, b in self.rechnen(f"untrennbar({json.dumps(text)})", anfang, ende)]
        self.assertEqual(stellen("Gleittage: 16 von 20"), ["16 von 20"])
        self.assertEqual(stellen("Pfeil am Ring = 80-%-Grenze"), ["80-%-Grenze"])
        self.assertEqual(stellen("Läuft seit 08:00 Std. (tickt)"), ["08:00 Std."])
        self.assertEqual(stellen("noch 26 Tage, 2,5 Tage Büro"), ["26 Tage", "2,5 Tage"])
        self.assertEqual(stellen("Saldo heute: −02:48, Ziel 07:30 bis 16:05 Uhr"), ["−02:48", "07:30 bis 16:05 Uhr"])
        self.assertEqual(stellen("von 40:00 in KW 48"), ["KW 48"])           # Uhrzeit allein: kein Umbruch darin möglich
        self.assertEqual(stellen("Quote 54,46 % und 80 %-Grenze"), ["54,46 %", "80 %-Grenze"])
        self.assertEqual(stellen("12.5 MB, 3 Gleittage, 2 Wochen"), ["12.5 MB", "3 Gleittage", "2 Wochen"])
        self.assertEqual(stellen("am 24.11.2026 – 30.11.2026"), ["24.11.2026 – 30.11.2026"])
        self.assertEqual(stellen("Version 20261123.2344"), [])          # Zahl ohne Einheit und ohne Paar: nichts, was getrennt werden kann
        self.assertEqual(stellen("Tagessoll 8 heute"), [])               # „8 heute“: kein Wertpaar, keine Einheit
        self.assertEqual(stellen("A4 und 3 hundert"), [])
        self.assertEqual(stellen("26\nvon 39"), [])                   # Zeilenwechsel (br) ist gewollt, kein Wertpaar über ihn
        # Zeichenkästen [Zeichen, oben, unten] (null: Leerzeichen ohne Kasten); Ergebnis: Text mit „ | “ an jedem Umbruch, "" ohne Umbruch
        stelle = lambda zeichen: self.rechnen(f"umbruchStelle({json.dumps(zeichen)})", anfang, ende)
        zeile = lambda text, oben, hoehe=16: [[c, None, None] if c == " " else [c, oben, oben + hoehe] for c in text]
        self.assertEqual(stelle(zeile("26 von", 0) + zeile(" 39", 20)), "26 von | 39")
        self.assertEqual(stelle(zeile("80-%-", 100) + zeile("Grenze", 119)), "80-%- | Grenze")
        self.assertEqual(stelle(zeile("26 von 39", 0)), "")
        self.assertEqual(stelle(zeile("08:00", 0, 40) + zeile(" Std.", 20, 16)), "")   # groß und klein auf einer Grundlinie
        self.assertEqual(stelle(zeile("1", 0, 20) + zeile("2", 16, 20)), "1 | 2")       # Zeilenhöhe kleiner als die Schrift: Kästen überlappen leicht
        self.assertEqual(stelle([]), "")
        # In der Seite: beide Funktionen und das Muster eingesetzt, je Block über alle Textknoten (Zahl und Einheit in verschiedenen Elementen),
        # ohne aria-hidden, Bildschirmleser-Text und SVG; messen() meldet jeden Fund
        hilfe = self.quelle[self.quelle.index("window.__umbruch"):]
        hilfe = hilfe[:hilfe.index("\n  window.")]
        for teil in ("untrennbar(", "umbruchStelle(", "aria-hidden", ".sr", "svg", "createRange", "getClientRects"):
            self.assertIn(teil, hilfe)
        self.assertIn("${untrennbar}", self.quelle)
        self.assertIn("${umbruchStelle}", self.quelle)
        self.assertIn("__umbruch()", self.funktion("async function messen("))
        self.assertIn("Zahl und Einheit über einen Zeilenumbruch getrennt", self.quelle)
        # einzige Ausnahme: Lizenztexte fremder Bausteine (wörtlich, nicht Text der App)
        self.assertIn(r"[/umbruch: .*getrennt: pre\.lizenz-text „/", self.quelle)

    def test_nachaufnahme_liest_die_konsole_an_ihrer_stelle(self):
        """Flackern im Gate (02.12.2026): zustandMitWiederholung las die neuen Konsolen-Meldungen ab laengen[3] (zweitesBild), konsole steht in
        ergebnisListen an Stelle 2. Dann gilt jeder Versuch mit einem früheren Hinweis als „neue Konsole“ und die Nachaufnahme entfiel."""
        z = self.funktion("async function zustandMitWiederholung(")
        self.assertIn("konsole.slice(stand.laengen[ergebnisListen().indexOf(konsole)])", z)
        self.assertNotIn("laengen[3]", z)

    def test_stabil_erst_spaet_ruhig_ist_kein_befund(self):
        """Stabilitätsprobe (02.12.2026): Bild 3 entscheidet gegen Bild 2. Folge a,b,b: erst spät ruhig, kein Befund, Bild 3 zählt weiter;
        a,b,a: einmaliger Fehlgriff (Hinweis); a,b,c: flackert."""
        anfang, ende = "// ---- Stabil-Urteil", "// ---- Ende Stabil-Urteil"
        urteil = lambda a, b, c: self.rechnen(f"stabilUrteil({json.dumps(a != c)}, {json.dumps(b != c)})", anfang, ende)
        spaet, fehlgriff, flackert = self.rechnen("[STABIL_SPAET, STABIL_FEHLGRIFF, STABIL_FLACKERT]", anfang, ende)
        self.assertEqual(urteil("a", "b", "b"), spaet)
        self.assertEqual(urteil("a", "b", "a"), fehlgriff)
        self.assertEqual(urteil("a", "b", "c"), flackert)
        p = self.funktion("async function stabilPruefen(")
        self.assertIn("await abweichung(zweites, drittes, name)", p)
        self.assertIn("return drittes", p)                         # Bild 3 geht in den Vergleich mit der Referenz
        m = self.funktion("async function messen(")
        self.assertIn("neu = await stabilPruefen(k, zustand, name, neu, ausschnitt, maske)", m)

    def test_nachaufnahme_im_ablauf(self):
        """Die Nachaufnahme stellt den Zustand frisch her (zustand()), nie bei --erneuern; verworfene Versuche lassen nichts in doku/design/abweichung
        zurück; besteht kein Versuch, gilt das Ergebnis des ersten. Gewartet wird zwischen __vorBild und dem Bild; am Ende eine Zählzeile."""
        z = self.funktion("async function zustandMitWiederholung(")
        for teil in ("ERNEUERN", "nurBildKippt(", "RASTER_WARTEN", "versuchVerwerfen(", "versuchEinsetzen(", "rasterNeu.push("):
            self.assertIn(teil, z)
        self.assertIn("ABWEICHUNG", self.funktion("function versuchVerwerfen("))
        self.assertIn('!erlaubt(k, z[0], "konsole", t)', z)        # Konsolen-Meldungen, die ERLAUBT deckt (gewollte 4xx), sperren nichts
        self.assertIn("erlaubt(k, zustand, art, text)", self.quelle[self.quelle.index("const melden"):])
        a = self.funktion("async function aufnehmen(")
        self.assertLess(a.index("__vorBild"), a.index("rasterWarten"))
        self.assertLess(a.index("rasterWarten"), a.index("captureScreenshot"))
        self.assertIn("REFERENZ_WEICHT", self.funktion("async function messen("))
        self.assertIn("BEZUG_WEICHT", self.funktion("function rundeVergleichen("))
        self.assertIn("Neu aufgenommen wegen Raster-Zeitpunkt: ${rasterNeu.length}", self.quelle)



@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class WikiRechnen(unittest.TestCase):
    """Reine Funktionen des Wiki-Ausschnitts (Block „Wiki-Ausschnitt“ in pruef_design.mjs), allein in Node."""

    def setUp(self):
        """Liest den Quelltext von pruef_design.mjs."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            self.quelle = f.read()

    def rechnen(self, ausdruck):
        """Wertet ausdruck mit dem Block „Wiki-Ausschnitt“ aus."""
        block = self.quelle[self.quelle.index("// ---- Wiki-Ausschnitt"):self.quelle.index("// ---- Ende Wiki-Ausschnitt")]
        aus = subprocess.run([shutil.which("node"), "-e", f"{block}\nconsole.log(JSON.stringify({ausdruck}));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_namen_und_zuordnung(self):
        """Bildname <Kombination>--<Zustand>--wiki-<Wiki-Bild>.jpg; Einträge mit Ausschnitt je Zustand und Kombination (ohne element: keins);
        Markierungen nummeriert ①②."""
        self.assertEqual(self.rechnen("wikiName('web-1280-dunkel--leer-sync.jpg', 'sync-koppeln')"), "web-1280-dunkel--leer-sync--wiki-sync-koppeln.jpg")
        je = self.rechnen("wikiJeZustand({a: {zustand: 'leer/sync', geraet: 'web', element: '#x'}, b: {zustand: 'leer/sync', geraet: 'handy', element: '#y'},"
                          " c: {zustand: 'start', geraet: 'web'}}, {web: 'web-1280-dunkel', handy: 'handy-375-dunkel'})")
        self.assertEqual(je, {"leer/sync": {"web-1280-dunkel": [["a", {"zustand": "leer/sync", "geraet": "web", "element": "#x"}]],
                                            "handy-375-dunkel": [["b", {"zustand": "leer/sync", "geraet": "handy", "element": "#y"}]]}})
        self.assertEqual(self.rechnen("[0, 1, 9].map(wikiMarke)"), ["①", "②", "⑩"])

    def test_mehrere_elemente_ein_kasten(self):
        """Trifft der Selektor mehrere Elemente, umfasst der Ausschnitt alle (vom ersten bis zum letzten)."""
        self.assertEqual(self.rechnen("wikiVereint([{left: 300, top: 500, right: 700, bottom: 540}, {left: 280, top: 900, right: 600, bottom: 950}])"),
                         {"left": 280, "top": 500, "right": 700, "bottom": 950})

    def test_rechteck_mit_rand_in_der_seite(self):
        """Rand um das Element, an den Rändern der Seite abgeschnitten; ganze Pixel; ohne Höchstbreite Maßstab 1."""
        self.assertEqual(self.rechnen("wikiRechteck({left: 300, top: 1200.4, right: 900, bottom: 1500}, 16, 1280, 3000)"),
                         {"x": 284, "y": 1184, "width": 632, "height": 332, "scale": 1})
        self.assertEqual(self.rechnen("wikiRechteck({left: 0, top: 5, right: 375, bottom: 2990}, 16, 375, 3000)"),
                         {"x": 0, "y": 0, "width": 375, "height": 3000, "scale": 1})
        self.assertEqual(self.rechnen("wikiRechteck({left: 0, top: 0, right: 1280, bottom: 900}, 0, 1280, 3000)"),
                         {"x": 0, "y": 0, "width": 1280, "height": 900, "scale": 1})

    def test_hoechstbreite_verkleinert(self):
        """Breiter als die Höchstbreite (Wiki: 800 px): Maßstab so, dass das Bild genau so breit wird; schmaler: Maßstab 1, nie vergrößert."""
        self.assertEqual(self.rechnen("wikiRechteck({left: 0, top: 0, right: 1000, bottom: 400}, 0, 1280, 3000, 800)"),
                         {"x": 0, "y": 0, "width": 1000, "height": 400, "scale": 0.8})
        self.assertEqual(self.rechnen("wikiRechteck({left: 0, top: 0, right: 375, bottom: 400}, 0, 375, 3000, 800)")["scale"], 1)
        self.assertEqual(self.rechnen("wikiMasse({width: 1000, height: 1200, scale: 0.8})"), [800, 960])

    # Zeile der Geräteliste wie darstellung.js: Text „Laptop, Version “, danach <span class="geraet-version">; Ergebnis: Text und hidden vor, im und nach dem Bild
    VERSION = ("const zeile = (text) => { const vor = {nodeType: 3, data: text}, v = {hidden: false, previousSibling: vor}; return [vor, v]; };"
               " const lauf = (zeilen) => { const zu = z => z.map(([vor, v]) => [vor.data, v.hidden]); const davor = zu(zeilen);"
               " const aus = wikiVersionAus(zeilen.map(z => z[1]), ', Version '); const im = zu(zeilen); wikiVersionZeigen(aus);"
               " return {davor, im, danach: zu(zeilen)}; };")

    def version(self, *texte):
        """Lauf von wikiVersionAus und wikiVersionZeigen über Zeilen mit den Texten texte vor der Version."""
        return self.rechnen(f"(() => {{ {self.VERSION} return lauf({json.dumps(list(texte))}.map(zeile)); }})()")

    def test_version_im_bild_weg_danach_wieder_da(self):
        """Im Bild: Version unsichtbar, „, Version “ aus dem Text davor entfernt; danach genau der alte Stand (Rundgang geht auf derselben Seite weiter)."""
        r = self.version("Laptop, Version ", "Handy von Anna, Version ")
        self.assertEqual(r["im"], [["Laptop", True], ["Handy von Anna", True]])
        self.assertEqual(r["danach"], r["davor"])
        self.assertEqual(r["davor"], [["Laptop, Version ", False], ["Handy von Anna, Version ", False]])

    def test_version_anderer_text_davor_bleibt(self):
        """Steht davor kein „, Version “, bleibt der Text unverändert; nur die Version selbst verschwindet im Bild."""
        r = self.version("Laptop ")
        self.assertEqual(r["im"], [["Laptop ", True]])
        self.assertEqual(r["danach"], [["Laptop ", False]])

    def test_version_ohne_geraete_nichts_zu_tun(self):
        """Keine Geräteliste auf der Seite: nichts geändert, kein Fehler."""
        self.assertEqual(self.version(), {"davor": [], "im": [], "danach": []})

    # Baum aus einfachen Knoten für wikiNachbarn: k(name, [links, oben, rechts, unten], {display, position}, kinder); Ergebnis: Namen der Nachbarn.
    BAUM = ("const k = (name, r, s = {}, kinder = []) => { const n = {name, r, s, children: kinder, parentElement: null};"
            " kinder.forEach(c => { c.parentElement = n; }); return n; };"
            " const nachbarn = (wurzel, ...namen) => { const alle = []; const lauf = n => { alle.push(n); n.children.forEach(lauf); }; lauf(wurzel);"
            " return wikiNachbarn(namen.map(x => alle.find(n => n.name === x)), n => ({display: 'block', position: 'static', ...n.s}),"
            " n => ({left: n.r[0], top: n.r[1], right: n.r[2], bottom: n.r[3]})).map(n => n.name); };")

    def nachbarn(self, baum, *ziele):
        """Namen der Knoten, die wikiNachbarn im Baum baum (Ausdruck mit k(…)) um die Ziele ziele ausblendet."""
        namen = ", ".join(f"'{z}'" for z in ziele)
        return self.rechnen(f"(() => {{ {self.BAUM} return nachbarn({baum}, {namen}); }})()")

    def test_nachbarn_ausserhalb_weg_dazwischen_bleibt(self):
        """Geschwister des Ziels und seiner Vorfahren außerhalb des Feldes verschwinden; was das Feld schneidet (zwischen zwei Zielen) bleibt;
        jeder Nachbar nur einmal, die Ziele, ihre Vorfahren und Kinder nie."""
        baum = ("k('body', [0, 0, 400, 2000], {}, [k('kopf', [0, 0, 400, 50]), k('inhalt', [0, 50, 400, 2000], {}, ["
                "k('vor', [0, 60, 400, 200]), k('a', [0, 210, 400, 300], {}, [k('a1', [0, 220, 400, 290])]), k('mitte', [0, 310, 400, 390]),"
                " k('b', [0, 400, 400, 500]), k('nach', [0, 510, 400, 700])])])")
        self.assertEqual(sorted(self.nachbarn(baum, "a", "b")), ["kopf", "nach", "vor"])

    def test_nachbarn_display_contents_zaehlt_ueber_kinder(self):
        """display:contents hat keinen eigenen Kasten (0 × 0): Es bleibt, wenn eines seiner Kinder im Feld liegt (Standard-Wochenstunden neben
        der HO-Auswahl, Prüfbefund 24.11.2026), und verschwindet, wenn keins drin liegt."""
        baum = ("k('body', [0, 0, 400, 900], {}, [k('form', [0, 0, 400, 900], {}, [k('ziel', [0, 100, 400, 200]),"
                " k('gruppe', [0, 0, 0, 0], {display: 'contents'}, [k('feld', [0, 150, 400, 190])]),"
                " k('leer', [0, 0, 0, 0], {display: 'contents'}, [k('weit', [0, 600, 400, 700])])])])")
        self.assertEqual(self.nachbarn(baum, "ziel"), ["leer"])

    def test_nachbarn_hinter_festem_vorfahr_alle_weg(self):
        """Liegt das Ziel in einem festen Vorfahr (Blatt), verschwindet neben ihm und seinen Vorfahren alles, auch was das Feld überlappt
        (die Seite hinter dem Blatt); innerhalb des Blatts gilt die Regel mit dem Feld."""
        baum = ("k('body', [0, 0, 400, 900], {}, [k('seite', [0, 0, 400, 900]), k('blatt', [0, 0, 400, 900], {position: 'fixed'}, ["
                "k('inh', [0, 300, 400, 900], {}, [k('kopf', [0, 300, 400, 340]), k('ziel', [0, 350, 400, 600]), k('fuss', [0, 800, 400, 900])])])])")
        self.assertEqual(sorted(self.nachbarn(baum, "ziel")), ["fuss", "kopf", "seite"])

    def test_marke_links_oder_rechts(self):
        """Marke ① steht links neben dem Rahmen; ragte sie dort aus der Seite (Knopf der linken Spalte am Handy, Gate 26.11.2026: „Gleittag“),
        steht sie rechts, wenn dort Platz ist. Sonst bleibt sie links (der Befund „ohne Rand“ meldet es)."""
        self.assertTrue(self.rechnen("wikiMarkeLinks({left: 200, right: 340}, 375)"))
        self.assertFalse(self.rechnen("wikiMarkeLinks({left: 20, right: 180}, 375)"))
        self.assertTrue(self.rechnen("wikiMarkeLinks({left: 20, right: 355}, 375)"))   # ganze Breite: rechts auch kein Platz
        self.assertIn("wikiMarkeLinks(", self.quelle[self.quelle.index("const markieren"):self.quelle.index("const kasten = ")])

    def test_ohne_rand(self):
        """Inhalt (Text, Bedienelement, Marke) näher als WIKI_RAND_MIN an der Bildkante ist ein Befund (Auftrag des Entwicklers 24.11.2026):
        Am Seitenrand kappt wikiRechteck den Rand, der Inhalt berührt dann die Kante. Der Hintergrund eines Blatts über die ganze Breite zählt nicht,
        nur sein Inhalt; was ganz außerhalb des Bildes liegt, auch nicht."""
        clip = "{x: 0, y: 100, width: 375, height: 300, scale: 1}"
        rand = lambda kaesten: self.rechnen(f"wikiOhneRand({kaesten}, {clip})")   # noqa: E731
        self.assertEqual(rand("[{left: 16, top: 120, right: 359, bottom: 380}]"), [])
        self.assertEqual(rand("[{left: 0.5, top: 120, right: 200, bottom: 140}]"), ["links"])
        self.assertEqual(rand("[{left: 16, top: 99, right: 376, bottom: 140}, {left: 16, top: 360, right: 200, bottom: 400}]"), ["oben", "rechts", "unten"])
        self.assertEqual(rand("[{left: 16, top: 500, right: 200, bottom: 520}]"), [])
        self.assertEqual(rand("[{left: 16, top: 120, right: 375, bottom: 140, was: 'svg.ic'}]"), ["rechts (svg.ic)"])   # Meldung nennt das Element
        self.assertIn("wikiOhneRand = ${wikiOhneRand}", self.quelle)
        kaesten = self.quelle[self.quelle.index("const inhaltKaesten"):self.quelle.index("window.__ausschnitt = ")]
        self.assertIn('closest(".sr")', kaesten)   # Text für Bildschirmleser ist unsichtbar (am Rand der Kachel: falscher Befund vom 25.11.2026)
        # Text in einem eigenen 1-px-Kasten mit overflow:hidden (span.band-lang am Handy, nur für Screenreader) zählt nicht: ungerollt kappt am Element
        # selbst, nicht erst an seinem Vorfahr (falscher Befund „berührt die Bildkante“ vom 10.12.2026)
        self.assertIn("for (let p = k; ", self.quelle[self.quelle.index("const ungerollt"):self.quelle.index("const inhaltKaesten")])
        self.assertRegex(self.quelle, r'melden\(k, zustand, "wiki", `Wiki-Ausschnitt \$\{datei\} ohne Rand')


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class TextReferenzen(unittest.TestCase):
    """Die abgelegten Text-Referenzen (doku/design/referenz/*.txt), ohne Node."""

    def test_text_referenzen_ohne_heimnetz(self):
        """Die abgelegten Texte enthalten keine Heimnetz-Angaben (Sperrliste der Weitergabe) und nicht den Namen dieses Rechners
        (als ganzes Wort, wie die Maske in textNormal)."""
        import socket
        from werkzeuge.bauen import weitergabe_bauen
        rechner = re.compile(rf"\b{re.escape(socket.gethostname())}\b", re.I)
        for name in sorted(n for n in os.listdir(REFERENZ) if n.endswith(".txt")):
            with open(os.path.join(REFERENZ, name), encoding="utf-8") as f:
                text = f.read()
            self.assertIsNone(weitergabe_bauen.VERBOTEN.search(text), name)
            self.assertIsNone(rechner.search(text), name)


def _schreiben(pfad, text=""):
    """Legt eine Datei mit Text an (Ordner dazu)."""
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


def _json_lesen(pfad):
    """Liest eine JSON-Datei."""
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class Uebergabe(unittest.TestCase):
    """pruefen() ohne Node und Chrome: Die Dauern je Teil (build/design-dauer-teil-*.json) sind nur Übergabe und danach weg, auch gefiltert und
    nach Abbruch. Das Protokoll der Prüf-Dienste ist je Lauf neu und wird nur bei einem Fehler genannt. Der Start räumt alte Temp-Ordner auf."""

    def setUp(self):
        """Legt einen Build-Ordner mit Dauern, einem abgebrochenen Teillauf und einem alten Fehlerprotokoll an."""
        self.hier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.hier, True)
        self.build = os.path.join(self.hier, "build")
        self.dauer, self.protokoll = os.path.join(self.build, "design-dauer.json"), os.path.join(self.build, "design-dienst.log")
        self.merker, self.sperre = os.path.join(self.build, "design-geprueft.json"), os.path.join(self.build, "design-lauf.lock")
        _schreiben(self.dauer, json.dumps({"a": 5, "b": 6}))
        _schreiben(os.path.join(self.build, "design-dauer-teil-9.json"), json.dumps({"a": 99}))   # abgebrochener Lauf mit mehr Teilen
        _schreiben(self.protokoll, "Fehler bei GET /api/alt: KeyError('x')\n")                    # Fehler eines früheren Laufs

    def lauf(self, *argumente, dienst="", warten=None, summen=None, rueckgabe=0, geaendert=(), grund=""):
        """pruefen() mit zwei Kombinationen; jeder Teil übergibt 7 s je Kombination, schreibt dienst ins Protokoll und endet mit rueckgabe.
        Teil i übergibt jedes zweite Bild aus geaendert (ab dem i-ten) in der Ablage der Runde. Rückgabe: Code, Ausgabe.
        Die Befehle der Teile stehen danach in self.befehle, ihre Anschlüsse in self.ports. rueckgabe als Liste: je gestarteter Teil der nächste Wert.
        grund: Abbruchgrund, den jeder Teil wie pruef_design.mjs in seine Grund-Datei (PRUEF_GRUND) schreibt."""
        self.befehle, self.ports = [], []
        rueckgaben = list(rueckgabe) if isinstance(rueckgabe, list) else None

        def teil(befehl, env, cwd):
            """Statt subprocess.Popen: ein Teil, der sofort fertig ist (oder beim Warten abbricht)."""
            self.befehle.append(befehl)
            self.ports.append(env["PRUEF_PORT"])
            with open(self.protokoll, "a", encoding="utf-8") as f:
                f.write(dienst)
            _schreiben(env["PRUEF_DAUER"], json.dumps(dict.fromkeys(befehl[befehl.index("--kombis") + 1].split(","), 7)))
            if grund:
                _schreiben(env["PRUEF_GRUND"], grund)
            teil_nr, teile = map(int, befehl[befehl.index("--teil") + 1].split("/"))
            ablage = os.path.join(self.hier, pruef_design.RUNDEN, befehl[befehl.index("--runde") + 1])
            _schreiben(os.path.join(ablage, f"geaendert-teil-{teil_nr}.txt"), "".join(n + "\n" for n in geaendert[teil_nr - 1::teile]))
            return mock.Mock(**{"wait.side_effect": warten, "wait.return_value": rueckgaben.pop(0) if rueckgaben is not None else rueckgabe})
        kombis = [{"name": n, "gewaehlt": 1, "alle": 1, "bilder": False, "rundgang": False} for n in ("a", "b")]
        summen = summen or {}
        with (mock.patch.multiple(pruef_design, HIER=self.hier, DAUER=self.dauer, MERKER=self.merker, SPERRE=self.sperre,
                                  DIENST_PROTOKOLL=self.protokoll, _liste=mock.Mock(return_value={"zustaende": dict(zip(summen, summen)), "phasen": {"demo": list(summen)}, "kombis": kombis}),
                                  seiten_summen=mock.Mock(return_value=summen), _stand=mock.Mock(return_value="s"),
                                  _freier_speicher=mock.Mock(return_value=None), alte_temp_ordner_loeschen=mock.DEFAULT) as ersetzt,
              mock.patch("shutil.which", return_value="node"), mock.patch("subprocess.Popen", side_effect=teil),
              contextlib.redirect_stdout(io.StringIO()) as aus):
            code = pruef_design.pruefen(argumente)
        if self.befehle:
            ersetzt["alte_temp_ordner_loeschen"].assert_called_once_with(tempfile.gettempdir(), mock.ANY)
        return code, aus.getvalue()

    def teil_dateien(self):
        """Übergabe-Dateien der Teile, die noch in build/ liegen."""
        return [n for n in os.listdir(self.build) if n.startswith("design-dauer-teil-")]

    def test_ungefiltert_gemerkt_und_uebergabe_geloescht(self):
        """Ein ungefilterter Lauf ohne Befund übernimmt die Dauern aller Teile und löscht die Übergaben; nur Startzeilen im Protokoll werden nicht genannt."""
        code, aus = self.lauf(dienst=pruef_design.DIENST_START + " 1, Daten in x\n")
        self.assertEqual(code, 0)
        self.assertEqual(_json_lesen(self.dauer), {"a": 7, "b": 7})                 # Teil 9 des abgebrochenen Laufs zählt nicht
        self.assertEqual(self.teil_dateien(), [])
        self.assertNotIn("design-dienst.log", aus)                                  # nur Startzeilen, der alte Fehler ist geleert

    def test_geaenderte_bilder_als_liste(self):
        """Jeder Teil übergibt die Bilder, die gegen doku/design/referenz abweichen oder keine haben (geaendert-teil-<i>.txt in der Ablage der Runde);
        pruefen() legt sie als geaendert.txt zusammen (sortiert, ein Dateiname je Zeile, ohne Abweichung leer) und löscht die Übergaben."""
        ablage = os.path.join(self.hier, pruef_design.RUNDEN, pruef_design.RUNDE_STANDARD)
        liste = os.path.join(ablage, pruef_design.GEAENDERT)
        self.lauf(geaendert=["web-768-hell--woche.jpg", "handy-375-dunkel--start.jpg", "web-1280-dunkel--monat.jpg"])
        self.assertEqual(pathlib.Path(liste).read_text(encoding="utf-8"), "handy-375-dunkel--start.jpg\nweb-1280-dunkel--monat.jpg\nweb-768-hell--woche.jpg\n")
        self.assertEqual([n for n in os.listdir(ablage) if n.startswith("geaendert-teil-")], [])
        self.lauf()
        self.assertEqual(pathlib.Path(liste).read_text(encoding="utf-8"), "")

    def test_gefiltert_nicht_gemerkt_und_uebergabe_geloescht(self):
        """Ein gefilterter Lauf (--nur) übernimmt, was die Teile übergeben (Zeit je Zustand, Auftrag Z3 14.12.2026; mit Stabilitätsprobe
        übergibt pruef_design.mjs nichts), löscht die Übergaben und nennt bei einem Dienst-Fehler das Protokoll."""
        code, aus = self.lauf("--nur", "x", dienst="Fehler bei GET /api/x: KeyError('a')\n")
        self.assertEqual(_json_lesen(self.dauer), {"a": 7, "b": 7})                 # je Zustand gemessen: gilt auch gefiltert
        self.assertEqual(self.teil_dateien(), [])
        self.assertIn("design-dienst.log", aus)                                     # Fehler eines Dienstes: Name des Protokolls

    def test_abbruch_loescht_uebergabe(self):
        """Ein abgebrochener Lauf (Strg+C) löscht die Übergaben der Teile trotzdem."""
        with self.assertRaises(KeyboardInterrupt):
            self.lauf(warten=KeyboardInterrupt)
        self.assertEqual(self.teil_dateien(), [])

    def geaendert(self, dateien, *argumente, stand="abc"):
        """pruefen(--geaendert) mit den Seiten start und urlaub, geändert gegen den Bezug stand (None: unbekannt): dateien. Rückgabe wie lauf()."""
        with mock.patch.multiple(pruef_design, bezug_stand=mock.Mock(return_value=stand), geaenderte_dateien=mock.Mock(return_value=dateien),
                                 _alter_text=mock.Mock(return_value=None)):
            return self.lauf("--geaendert", *argumente, summen={"start": "a", "urlaub": "b"})

    def test_geaendert_gemeinsam_ist_voller_lauf(self):
        """--geaendert, und eine gemeinsame Datei (Rechenkern) ist geändert: voller Lauf ohne --seiten, mit --gate-bilder wird der Stand für
        vor_dem_bau gemerkt; die Ausgabe nennt vorab Zahl der Zustände, Kombinationen und den Grund je Datei."""
        code, aus = self.geaendert(["app/kern/regeln.py"], pruef_design.GATE_BILDER)
        self.assertEqual(code, 0)
        self.assertIn("geprüft werden 2 Zustände in 2 Kombinationen", aus)
        self.assertIn("app/kern/regeln.py", aus)
        self.assertFalse(any("--seiten" in b or "--geaendert" in b for b in self.befehle), self.befehle)
        self.assertEqual(_json_lesen(self.merker)["stand"], "s")

    def test_geaendert_eine_seite(self):
        """--geaendert nach einer Änderung im CSS einer Seite: nur diese Seite, in allen Kombinationen (kein --voll)."""
        code, aus = self.geaendert(["app/web/seiten/urlaub.css", "README.md"], "main")
        self.assertEqual(code, 0)
        self.assertTrue(self.befehle)
        self.assertTrue(all(b[b.index("--seiten") + 1] == "urlaub" and "--voll" not in b and "main" not in b for b in self.befehle), self.befehle)
        self.assertIn("geprüft werden 1 Zustände", aus)

    def test_geaendert_nichts_betroffen(self):
        """--geaendert, nur Doku geändert: kein Lauf, 0 Befunde."""
        code, aus = self.geaendert(["README.md"])
        self.assertEqual((code, self.befehle), (0, []))
        self.assertIn("0 Befunde", aus)

    def test_geaendert_unbekannter_bezug(self):
        """--geaendert mit einem Bezug, den git nicht kennt: kein Lauf, Rückgabe 2; ohne Bezug und ohne Release-Tag: alles."""
        code, aus = self.geaendert([], "gibtsnicht", stand=None)
        self.assertEqual((code, self.befehle), (2, []))
        self.assertIn("gibtsnicht", aus)
        code, aus = self.geaendert(None, stand=None)
        self.assertEqual(code, 0)
        self.assertFalse(any("--seiten" in b for b in self.befehle), self.befehle)

    def test_texte_anlegen_merkt_nichts(self):
        """--texte-anlegen schreibt Referenzen (wie --erneuern): Der Lauf wird nicht als grün gemerkt, auch ohne Befund."""
        code, _ = self.lauf("--texte-anlegen", summen={"start": "a", "urlaub": "b"})
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.merker))

    def test_befund_oder_fehlender_text_benannt(self):
        """Endet ein Teil mit 1 (Befund oder fehlende Text-Referenz), nennt die Schlusszeile beides."""
        code, aus = self.lauf("--nur", "x", rueckgabe=1)
        self.assertEqual(code, 1)
        self.assertIn("Design-Prüfung gesamt: Befunde oder fehlende Text-Referenzen (siehe die Teile oben)", aus)

    def gate(self, dateien, *argumente):
        """pruefen(--gate) mit den Seiten start und urlaub, geändert seit dem Release-Tag: dateien (None: kein Tag). Rückgabe wie lauf()."""
        with mock.patch.object(pruef_design, "geaenderte_dateien", return_value=dateien):
            return self.lauf(pruef_design.GATE, *argumente, summen={"start": "a", "urlaub": "b"})

    def test_gate_betroffene_seite_voll_rest_stichprobe(self):
        """--gate: Die Seiten der Änderungen laufen voll, die übrigen nur in der Stichprobe (--voll an die Teile, nie --gate); die Ausgabe nennt
        beides. Der Stand gilt danach für vor_dem_bau, die Seiten-Merker nur für die voll geprüften; die Dauern je Zustand der Teile gelten (Auftrag Z3)."""
        code, aus = self.gate(["app/web/seiten/urlaub.js", "README.md"])
        self.assertEqual(code, 0)
        self.assertTrue(all(b[b.index("--voll") + 1] == "urlaub" and pruef_design.GATE not in b for b in self.befehle), self.befehle)
        self.assertIn("voll: urlaub", aus)
        self.assertIn("Stichprobe (" + ", ".join(pruef_design.STICHPROBE) + "): start", aus)
        self.assertEqual(_json_lesen(self.merker), {"stand": "s", "seiten": {"urlaub": "b"}})
        self.assertEqual(_json_lesen(self.dauer), {"a": 7, "b": 7})

    def test_gate_nur_doku_alles_stichprobe(self):
        """--gate ohne betroffene Seite: alle Seiten nur in der Stichprobe (--voll -), ausdrücklich genannt; nur die Kombinationen der
        Stichprobe starten (hier "a" von "a" und "b")."""
        with mock.patch.object(pruef_design, "STICHPROBE", ("a",)):
            code, aus = self.gate(["README.md", "tests/test_x.py"])
        self.assertEqual(code, 0)
        self.assertTrue(all(b[b.index("--voll") + 1] == "-" for b in self.befehle))
        self.assertEqual(["a"], [b[b.index("--kombis") + 1] for b in self.befehle])
        self.assertIn("voll: keine Seite", aus)
        self.assertEqual(_json_lesen(self.merker)["stand"], "s")

    def test_gate_gemeinsame_datei_oder_kein_tag_alles_voll(self):
        """--gate mit einer gemeinsamen Datei (Grundlage, Python der App, Prüfwerkzeug) oder ohne Release-Tag: alles voll, ohne --voll."""
        for dateien in (["app/web/grundlage.css"], ["app/kern/regeln.py"], None):
            with self.subTest(dateien=dateien):
                with contextlib.suppress(FileNotFoundError):
                    os.remove(self.merker)                                  # sonst gilt der Stand des vorigen Durchgangs schon als geprüft
                code, aus = self.gate(dateien)
                self.assertEqual(code, 0)
                self.assertFalse(any("--voll" in b or pruef_design.GATE in b for b in self.befehle))
                self.assertIn("alle Seiten voll", aus)

    def test_gate_nicht_mit_anderer_auswahl(self):
        """--gate wählt selbst: mit --nur, --seiten, --schnell, --geaendert, --erneuern oder --texte-anlegen nicht gestartet (2)."""
        for schalter in (["--nur", "x"], ["--seiten", "start"], ["--schnell"], ["--geaendert"], ["--erneuern"], ["--texte-anlegen"]):
            with self.subTest(schalter=schalter):
                code, aus = self.gate([], *schalter)
                self.assertEqual(code, 2)
                self.assertEqual(self.befehle, [])

    def test_port_fehler_einmal_wiederholt(self):
        """Endet ein Teil mit PORT_FEHLER (der Prüf-Dienst startet nicht), läuft er einmal mit neuem Anschluss nach; danach grün: 0, sonst 2."""
        code, aus = self.lauf(rueckgabe=[pruef_design.PORT_FEHLER, 0, 0])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.befehle), 3)
        self.assertEqual(self.befehle[2], self.befehle[0])
        self.assertNotEqual(self.ports[2], self.ports[0])
        self.assertIn("noch einmal", aus)
        code, aus = self.lauf(rueckgabe=[pruef_design.PORT_FEHLER, 0, pruef_design.PORT_FEHLER])
        self.assertEqual(code, 2)
        self.assertEqual(len(self.befehle), 3)
        self.assertIn("Design-Prüfung gesamt: abgebrochen", aus)

    def test_abbruch_einmal_wiederholt(self):
        """Bricht ein Teil ohne Befund ab (2, etwa Chrome antwortet unter Last nicht), läuft er einmal mit neuem Anschluss nach, bevor
        abgebrochen gemeldet wird; danach grün: 0."""
        code, aus = self.lauf(rueckgabe=[2, 0, 0])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.befehle), 3)
        self.assertEqual(self.befehle[2], self.befehle[0])
        self.assertNotEqual(self.ports[2], self.ports[0])
        self.assertIn("Teil 1/2 noch einmal", aus)
        self.assertIn("Design-Prüfung gesamt: 0 Befunde", aus)

    def test_konfig_fehler_nicht_wiederholt(self):
        """Lehnt ein Teil seine Einstellungen ab (KONFIG_FEHLER, etwa kein Chrome oder ein falscher Rundenname), läuft er nicht noch einmal:
        Der zweite Versuch scheiterte genauso. Der Lauf meldet abgebrochen (2)."""
        code, aus = self.lauf(rueckgabe=[pruef_design.KONFIG_FEHLER, 0], grund="Kein Chrome oder Edge gefunden.")
        self.assertEqual(code, 2)
        self.assertEqual(len(self.befehle), 2)
        self.assertNotIn("noch einmal", aus)
        self.assertIn("Design-Prüfung gesamt: abgebrochen (Teil 1/2: Kein Chrome oder Edge gefunden.)", aus)

    def test_abbruch_nennt_teil_und_grund(self):
        """Bricht der Teil auch im zweiten Versuch ab, nennt die Gesamtzeile Teil und Grund (aus PRUEF_GRUND); die Grund-Dateien sind danach weg."""
        code, aus = self.lauf(rueckgabe=[0, 2, 2], grund="Chrome antwortet nicht (Page.navigate).")
        self.assertEqual(code, 2)
        self.assertEqual(len(self.befehle), 3)
        self.assertIn("Teil 2/2 noch einmal: Chrome antwortet nicht (Page.navigate).", aus)
        self.assertIn("Design-Prüfung gesamt: abgebrochen (Teil 2/2: Chrome antwortet nicht (Page.navigate).)", aus)
        self.assertEqual([n for n in os.listdir(self.build) if n.startswith("design-grund-teil-")], [])

    def test_unbekannter_ausgang_zaehlt_als_abbruch(self):
        """Ein Teil, der ohne eigenen Ausgang endet (Absturz von Node, beendet), zählt nicht als Befund: einmal nach, sonst abgebrochen mit dem Ausgang."""
        absturz = 3221225477                                                     # 0xC0000005, Zugriffsverletzung unter Windows
        code, aus = self.lauf(rueckgabe=[absturz, 0, absturz])
        self.assertEqual(code, 2)
        self.assertEqual(len(self.befehle), 3)
        self.assertIn(f"Design-Prüfung gesamt: abgebrochen (Teil 1/2: Ausgang {absturz})", aus)

    def test_leerer_teil_startet_nicht(self):
        """Ein Teil ohne Kombination (alle Gewichte 0) startet nicht; mit leerem --kombis prüfte er sonst alle Kombinationen."""
        _schreiben(self.dauer, json.dumps({"a": {"je": 0, "rundgang": 0}, "b": {"je": 0, "rundgang": 0}}))
        self.lauf()
        self.assertTrue(self.befehle)
        self.assertTrue(all(b[b.index("--kombis") + 1] for b in self.befehle))

    def test_sperre_ein_lauf_je_arbeitskopie(self):
        """Läuft schon eine Prüfung (Sperre mit lebender Prozessnummer), endet ein zweiter Lauf mit 2, ohne etwas anzufassen; danach ist die Sperre weg."""
        wartet = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(wartet.wait)
        self.addCleanup(wartet.kill)
        _schreiben(self.sperre, str(wartet.pid))
        code, aus = self.lauf()
        self.assertEqual(code, 2)
        self.assertIn(f"Design-Prüfung läuft schon (PID {wartet.pid})", aus)
        self.assertIn(os.path.join("build", "design-lauf.lock"), aus)              # wie man eine liegen gebliebene Sperre loswird
        self.assertEqual(self.befehle, [])
        os.remove(self.sperre)
        self.assertEqual(self.lauf()[0], 0)
        self.assertFalse(os.path.exists(self.sperre))                              # nach dem Lauf freigegeben

    def test_verwaiste_sperre_wird_uebernommen(self):
        """Gehört die Sperre einem beendeten Prozess (abgebrochener Lauf), übernimmt der neue Lauf sie."""
        weg = subprocess.Popen([sys.executable, "-c", "pass"])
        weg.wait()
        _schreiben(self.sperre, str(weg.pid))
        self.assertEqual(pruef_design.sperren(self.sperre), 0)
        with open(self.sperre, encoding="utf-8") as f:
            self.assertEqual(f.read(), str(os.getpid()))

    def test_alte_sperre_mit_lebender_nummer_wird_uebernommen(self):
        """Ist die Sperre älter als SPERRE_FRIST, gilt sie als verwaist, auch wenn ihre Nummer gerade lebt (nach hartem Abbruch neu vergeben)."""
        wartet = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(wartet.wait)
        self.addCleanup(wartet.kill)
        _schreiben(self.sperre, str(wartet.pid))
        self.assertEqual(pruef_design.sperren(self.sperre), wartet.pid)
        alt = time.time() - pruef_design.SPERRE_FRIST - 60
        os.utime(self.sperre, (alt, alt))
        self.assertEqual(pruef_design.sperren(self.sperre), 0)
        with open(self.sperre, encoding="utf-8") as f:
            self.assertEqual(f.read(), str(os.getpid()))

    def test_unbekannte_option_startet_keinen_lauf(self):
        """--help oder ein Tippfehler: Schalterliste und Ende mit 2, kein Lauf (früher startete --help den Gesamtlauf)."""
        for argumente in (["--help"], ["--nur"], ["--seiten"], ["--ohne-ausnahme"], ["--schnel"]):
            code, aus = self.lauf(*argumente)
            self.assertEqual(code, 2, argumente)
            self.assertIn("--ohne-ausnahme", aus)
            self.assertEqual(self.befehle, [], argumente)

    def test_liste_lehnt_ab(self):
        """Lehnt pruef_design.mjs die Auswahl ab (etwa --ohne-ausnahme ohne passende Ausnahme), endet der Lauf mit 2 und seiner Meldung."""
        fehler = subprocess.CalledProcessError(2, "node", stderr="Keine Ausnahme passt zu --ohne-ausnahme x")
        with mock.patch.object(pruef_design, "_liste", side_effect=fehler), mock.patch.object(pruef_design, "SPERRE", self.sperre), \
                mock.patch("shutil.which", return_value="node"), contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertEqual(pruef_design.pruefen(["--ohne-ausnahme", "x"]), 2)
        self.assertIn("Keine Ausnahme passt", aus.getvalue())
        self.assertFalse(os.path.exists(self.sperre))

    def test_bekannte_optionen(self):
        """Alle Schalter der Anleitung werden angenommen; --erneuern auch ohne Muster."""
        for argumente in (["--schnell"], ["--erneuern"], ["--erneuern", "start"], ["--texte-anlegen"], ["--umgekehrt", "--ohne-ausnahme", "x", "--nur", "a", "--seiten", "start"],
                          ["--ohne-bildbefund", "--bezug", "build/design-runde/1.6", "--runde", "2.1"], ["--ohne-bezug"]):
            self.assertEqual(pruef_design.optionen_fehler(argumente), "", argumente)
        for argumente in (["--bezug"], ["--runde"]):
            self.assertIn("braucht einen Wert", pruef_design.optionen_fehler(argumente))

    def runde(self, name, datei=""):
        """Ordner build/design-runde/<name> mit einer Datei darin (wie von einem früheren Lauf); Rückgabe: der Ordner."""
        ordner = os.path.join(self.build, "design-runde", name)
        _schreiben(os.path.join(ordner, datei or "handy-375-hell--krank.jpg"), "x")
        return ordner

    def test_runde_ablage_an_die_teile(self):
        """Jeder Lauf legt seine Bilder und Texte in build/design-runde/<runde> ab (ohne --runde: „letzter“). Der Ordner wird vorher geleert,
        die Teile bekommen denselben Namen und den Bezug."""
        alt = self.runde("letzter", "alt.jpg")
        bezug = self.runde("1.6")
        code, aus = self.lauf("--bezug", "build/design-runde/1.6")
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(os.path.join(alt, "alt.jpg")))                  # Bilder eines früheren Laufs gleichen Namens sind weg
        self.assertTrue(os.listdir(bezug))                                               # der Bezug bleibt
        self.assertTrue(all(b[b.index("--runde") + 1] == "letzter" and b[b.index("--bezug") + 1] == "build/design-runde/1.6" for b in self.befehle))
        self.assertIn(os.path.join("build", "design-runde", "letzter"), aus)
        self.lauf("--runde", "2.1")
        self.assertTrue(all(b[b.index("--runde") + 1] == "2.1" for b in self.befehle))

    def test_runde_und_bezug_abgelehnt(self):
        """Ende mit 2 ohne Lauf: Bezug fehlt oder ohne Bild (ein Gate gegen einen leeren Ordner hätte 0 Befunde), Bezug ist die eigene Ablage
        (würde vorher geleert), Name der Runde mit Pfad oder Nicht-ASCII (wie in pruef_design.mjs), benannte Ablage gibt es schon (ein Teillauf
        zerstörte sonst den Bezug eines Gates), --erneuern oder --texte-anlegen mit --ohne-bildbefund."""
        self.runde("x")
        self.runde("letzter")
        self.runde("nur-text", "a.txt")
        for argumente, text in ((["--bezug", "build/design-runde/gibt-es-nicht"], "Bezug fehlt"),
                                (["--bezug", "build/design-runde/nur-text"], "Bezug ohne Bild"),
                                (["--runde", "x", "--bezug", "build/design-runde/x"], "eigene Ablage"),
                                (["--bezug", "build/design-runde/letzter"], "eigene Ablage"),
                                (["--runde", "../x"], "Name der Runde"), (["--runde", ".."], "Name der Runde"), (["--runde", "ä"], "Name der Runde"),
                                (["--runde", "x", "--seiten", "hilfe"], "Ablage x gibt es schon"),
                                (["--erneuern", "--ohne-bildbefund"], "--ohne-bildbefund"), (["--texte-anlegen", "--ohne-bildbefund"], "--ohne-bildbefund")):
            code, aus = self.lauf(*argumente)
            self.assertEqual(code, 2, argumente)
            self.assertIn(text, aus, argumente)
            self.assertEqual(self.befehle, [], argumente)
        self.assertTrue(os.listdir(os.path.join(self.build, "design-runde", "x")))       # nichts geleert

    def test_erneuern_muster_nur_mit_nur_oder_seiten(self):
        """--erneuern <Muster> ohne --nur/--seiten liefe über alle Zustände (das Muster wählt nur, was abgelegt wird): Abbruch vor dem Lauf-Platz.
        Ohne Muster, auto und mit --nur oder --seiten bleibt es erlaubt."""
        code, aus = self.lauf("--erneuern", "hilfe/zutun-liste")
        self.assertEqual(code, 2)
        self.assertIn("--erneuern <Muster> nur zusammen mit --nur <Muster>", aus)
        self.assertEqual(self.befehle, [])
        for argumente in (["--erneuern"], ["--erneuern", "auto"], ["--nur", "x", "--erneuern", "x"], ["--seiten", "hilfe", "--erneuern", "x"]):
            self.assertEqual("", pruef_design.auswahl_fehler(argumente), argumente)

    def gruen(self):
        """Inhalt der Merkdatei des letzten grünen Laufs (leer, wenn es sie nicht gibt)."""
        pfad = os.path.join(self.build, "design-runde", pruef_design.GRUEN_DATEI)
        return pathlib.Path(pfad).read_text(encoding="utf-8").strip() if os.path.exists(pfad) else ""

    def bezug_der_teile(self):
        """Wert hinter --bezug in den Befehlen der Teile (None ohne --bezug); --ohne-bezug erreicht die Teile nie."""
        self.assertFalse(any(pruef_design.OHNE_BEZUG in b for b in self.befehle))
        werte = {b[b.index("--bezug") + 1] if "--bezug" in b else None for b in self.befehle}
        self.assertEqual(len(werte), 1)
        return werte.pop()

    def test_gruener_benannter_lauf_wird_bezug(self):
        """Ein benannter, ungefilterter Lauf ohne Befund wird gemerkt; der nächste Lauf ohne --bezug vergleicht gegen ihn und sagt das."""
        self.assertEqual(self.lauf("--runde", "r1")[0], 0)
        self.assertEqual(self.gruen(), "r1")
        _schreiben(os.path.join(self.build, "design-runde", "r1", "web-1280-hell--start.jpg"), "x")
        code, aus = self.lauf("--runde", "r2")
        self.assertEqual(code, 0)
        self.assertEqual(os.path.normpath(self.bezug_der_teile()), os.path.join(pruef_design.RUNDEN, "r1"))
        self.assertIn("r1", aus)
        self.assertEqual(self.gruen(), "r2")
        self.lauf("--runde", "r3", "--bezug", "build/design-runde/r1")         # eigener Bezug geht vor
        self.assertEqual(self.bezug_der_teile(), "build/design-runde/r1")

    def test_ohne_bezug_und_wird_trotzdem_gemerkt(self):
        """--ohne-bezug schaltet den Vergleich ab; ein grüner Lauf damit wird gemerkt (Ausweg nach einer gewollten Änderung)."""
        self.lauf("--runde", "r1")
        _schreiben(os.path.join(self.build, "design-runde", "r1", "web-1280-hell--start.jpg"), "x")
        self.assertEqual(self.lauf("--runde", "r2", pruef_design.OHNE_BEZUG)[0], 0)
        self.assertIsNone(self.bezug_der_teile())
        self.assertEqual(self.gruen(), "r2")
        code, aus = self.lauf(pruef_design.OHNE_BEZUG, "--bezug", "build/design-runde/r1")
        self.assertEqual((code, self.befehle), (2, []))
        self.assertIn("--ohne-bezug", aus)

    def test_nicht_gemerkt(self):
        """Nicht gemerkt: Befund, Filter (Teil-Bezug machte im vollen Lauf jedes andere Bild zu „fehlt im Bezug“), --ohne-bildbefund,
        Lauf ohne Namen (seine Ablage „letzter“ überschreibt der nächste Lauf)."""
        for argumente, rueckgabe in ((("--runde", "a1"), 1), (("--runde", "a2", "--nur", "x"), 0), (("--runde", "a3", "--seiten", "start"), 0),
                                     (("--runde", "a4", "--schnell"), 0), (("--runde", "a5", "--ohne-bildbefund"), 0), ((), 0)):
            self.lauf(*argumente, rueckgabe=rueckgabe)
            self.assertEqual(self.gruen(), "", argumente)

    def test_gemerkter_bezug_fehlt(self):
        """Gibt es den gemerkten Ordner nicht mehr (oder ohne Bild): Hinweis, Lauf ohne Bezug, kein Abbruch."""
        _schreiben(os.path.join(self.build, "design-runde", pruef_design.GRUEN_DATEI), "weg\n")
        code, aus = self.lauf("--runde", "r1")
        self.assertEqual(code, 0)
        self.assertIsNone(self.bezug_der_teile())
        self.assertIn("weg", aus)

    def test_ohne_bildbefund_merkt_nichts(self):
        """--ohne-bildbefund übergeht Abweichungen gegen die Referenzen: Der Lauf gilt nicht als grün für --geaendert und vor_dem_bau."""
        code, _ = self.lauf("--ohne-bildbefund", summen={"start": "a", "urlaub": "b"})
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.merker))

    def test_hinweis_zu_ho_hosts_ist_kein_fehler(self):
        """Der Prüf-Dienst läuft ohne HO_HOSTS (nur 127.0.0.1) und meldet beim Start jedes Mal den Hinweis HOSTS_LEER aus app/server.py: kein Fehler
        (sonst nannte jeder Lauf das Protokoll, im Lauf vom 21.11.2026 mit 1173 solchen Zeilen und keiner anderen)."""
        with open(os.path.join(pruef_design.HIER, "app", "server.py"), encoding="utf-8") as f:
            self.assertIn(f'HOSTS_LEER = ("{pruef_design.DIENST_HINWEIS}', f.read())
        _schreiben(self.protokoll, f"{pruef_design.DIENST_HINWEIS} HO_HOSTS ist leer …\n{pruef_design.DIENST_START} 1\n")
        self.assertFalse(pruef_design.dienst_fehler(self.protokoll))

    def test_startzeile_wie_im_dienst(self):
        """DIENST_START ist die Startzeile von app/server.py; ein fehlendes Protokoll ist kein Fehler."""
        self.assertFalse(pruef_design.dienst_fehler(os.path.join(self.build, "fehlt.log")))
        with open(os.path.join(pruef_design.HIER, "app", "server.py"), encoding="utf-8") as f:
            self.assertIn(f'print(f"{pruef_design.DIENST_START} ', f.read())         # sonst hielte jeder Lauf die Startzeilen für Fehler


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class AnmeldedienstDienst(unittest.TestCase):
    """pruef_design.py --anmeldedienst: der Anmeldedienst für die Seiten-Zustände (zwei Personen, Passwort aus dem Aufruf, nur 127.0.0.1)."""

    def test_zeigt_anmeldeseite_ohne_namen_der_personen(self):
        """N14: Die Anmeldeseite des Prüf-Dienstes fragt nach dem Namen und nennt keine Person (keine Auswahl mehr)."""
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        dienst = subprocess.Popen([sys.executable, os.path.join(pruef_design.HIER, "pruef_design.py"), "--anmeldedienst", str(port), daten, "Pruef-Passwort-1"],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        self.addCleanup(dienst.stdout.close)
        self.addCleanup(dienst.wait)
        self.addCleanup(dienst.kill)
        self.assertEqual(dienst.stdout.readline().strip(), f"{pruef_design.ANMELDEDIENST_START} {port}")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/anmelden", timeout=10) as antwort:
            seite = antwort.read().decode("utf-8")
        self.assertIn('name="benutzer"', seite)
        for _, anzeige in pruef_design.ANMELDEDIENST_PERSONEN:
            self.assertNotIn(anzeige, seite)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class DienstEnde(unittest.TestCase):
    """Vor jedem Beenden des Prüf-Dienstes einer Kombination verlässt Chrome die Seite der App: sonst fragt ihr Takt (seiteAktuellHalten) den
    beendeten Dienst und die Konsole meldet ERR_CONNECTION_REFUSED beim letzten Zustand (voller Lauf 30.11.2026, woche/sichern-band-sync/akzente)."""

    def test_seite_verlassen_vor_dienst_beenden(self):
        mjs = pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs").read_text(encoding="utf-8")
        kombi = mjs[mjs.index("async function kombi("):mjs.index("let code = 1;")]
        self.assertIn("finally { await seiteVerlassen(); await dienstBeenden(dienst);", kombi)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class VorratDienst(unittest.TestCase):
    """pruef_design.py --dienst <Port> <Daten> --vorrat: Python und die App sind geladen, der Anschluss wird erst nach einer Zeile auf stdin belegt
    (pruef_design.mjs hält so je Teil einen Dienst bereit, ein Neustart wartet nicht auf den Start von Python). Ohne Zeile (stdin zu) endet er still."""

    def starten(self):
        """Startet einen Dienst im Vorrat an einem freien Anschluss: (Prozess, Port)."""
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        port = pruef_design._freie_ports(1)[0]
        dienst = subprocess.Popen([sys.executable, os.path.join(pruef_design.HIER, "pruef_design.py"), "--dienst", str(port), daten, pruef_design.VORRAT],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        self.addCleanup(dienst.stdout.close)
        self.addCleanup(dienst.wait)
        self.addCleanup(dienst.kill)
        return dienst, port

    def test_belegt_den_anschluss_erst_auf_zeichen(self):
        dienst, port = self.starten()
        time.sleep(1)
        with socket.socket() as s:
            self.assertNotEqual(s.connect_ex(("127.0.0.1", port)), 0)             # noch kein Dienst am Anschluss
        dienst.stdin.write("los\n")
        dienst.stdin.close()
        self.assertTrue(any(dienst.stdout.readline().startswith(pruef_design.DIENST_START) for _ in range(2)))   # davor ggf. der Hinweis zu HO_HOSTS
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=10) as antwort:
            self.assertEqual(antwort.status, 200)

    def test_wartet_bis_der_anschluss_frei_ist(self):
        """Hält der eben beendete Dienst den Anschluss noch (Windows gibt ihn verzögert frei; im vollen Lauf 22.11.2026 brach so ein Teil ab:
        WinError 10048), wartet der Dienst aus dem Vorrat, statt abzustürzen."""
        dienst, port = self.starten()
        alt = socket.socket()
        alt.bind(("127.0.0.1", port))
        alt.listen()
        dienst.stdin.write("los\n")
        dienst.stdin.close()
        time.sleep(1)
        alt.close()
        self.assertTrue(any(dienst.stdout.readline().startswith(pruef_design.DIENST_START) for _ in range(2)))

    def test_ohne_zeichen_endet_er_still(self):
        dienst, _ = self.starten()
        dienst.stdin.close()
        self.assertEqual(dienst.wait(timeout=30), 0)
        self.assertEqual(dienst.stdout.read(), "")                                # nichts im Protokoll der Prüf-Dienste


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class PruefVersion(unittest.TestCase):
    """Die Beispielgeräte der Demo (Seite Synchronisieren) nennen im Prüf-Dienst immer dieselbe Version, nie die echte (Plan Abläufe, Punkt 10):
    sonst bricht jede neue Version die Referenzen der Sync-Zustände."""

    def test_version_ist_fest_und_hat_die_form_der_version(self):
        self.assertEqual(pruef_design.PRUEF_VERSION, "20261118.1030")             # aus FEST (feste Uhr der Prüfung)
        self.assertRegex(pruef_design.PRUEF_VERSION, r"\d{8}\.\d{4}")

    def test_beispielgeraete_der_demo_tragen_die_pruefversion(self):
        sys.path.insert(0, os.path.join(pruef_design.HIER, "app"))
        self.addCleanup(sys.path.remove, os.path.join(pruef_design.HIER, "app"))
        from daten import demo
        with mock.patch.object(demo, "VERSION", "20990101.0000"):                 # eine „echte“ Version, die nie in einem Bild stehen darf
            pruef_design.demo_version_festlegen()
            geraete = demo.beispiel_geraete(__import__("random").Random("x"), "server", datetime.date(2026, 11, 18))
        self.assertTrue(geraete)
        self.assertEqual({g["app"] for g in geraete}, {pruef_design.PRUEF_VERSION})

    def test_dienst_legt_sie_fest_bevor_die_app_laeuft(self):
        quelle = inspect.getsource(pruef_design.dienst)
        self.assertIn("demo_version_festlegen()", quelle)
        self.assertLess(quelle.index("demo_version_festlegen()"), quelle.index("runpy.run_path"))


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class TempOrdner(unittest.TestCase):
    """Aufräumen liegen gebliebener Wegwerf-Ordner im Temp-Ordner (alte_temp_ordner_loeschen)."""
    """Wegwerf-Ordner abgebrochener Läufe (Chrome-Profil, Daten je Dienst) im Temp-Ordner: weg, wenn älter als ein Tag; sonst bleibt alles."""

    def test_alte_temp_ordner_loeschen(self):
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        jetzt = time.time()
        alt = jetzt - pruef_design.TEMP_FRIST - 60
        ordner = {"pruef-design-a1B2c3": alt, "pruef-daten-Z9y8X7": alt,             # liegen geblieben: weg
                  "pruef-design-n3u4e5": jetzt - 60,                                   # vielleicht ein laufender Lauf einer anderen Arbeitskopie
                  "pruef-a1B2c3": alt, "pruef-design-zu-lang": alt, "anderes": alt}    # andere Werkzeuge, fremde Namen
        for name, zeit in ordner.items():
            _schreiben(os.path.join(temp, name, "Default", "Datei"), "x")
            os.utime(os.path.join(temp, name), (zeit, zeit))                           # erst befüllen: Schreiben im Ordner setzt die Zeit neu
        datei = os.path.join(temp, "pruef-daten-d4t3i1")                               # Datei mit passendem Namen: nur Ordner zählen
        _schreiben(datei)
        os.utime(datei, (alt, alt))
        pruef_design.alte_temp_ordner_loeschen(temp, jetzt)
        self.assertEqual(sorted(os.listdir(temp)), ["anderes", "pruef-a1B2c3", "pruef-daten-d4t3i1", "pruef-design-n3u4e5", "pruef-design-zu-lang"])

    def test_verschwundener_eintrag_bricht_nicht_ab(self):
        """Löscht eine andere Arbeitskopie einen Ordner zwischen Auflisten und stat, geht das Aufräumen mit dem nächsten weiter."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        jetzt = time.time()
        alt = jetzt - pruef_design.TEMP_FRIST - 60
        for name in ("pruef-design-a1B2c3", "pruef-daten-Z9y8X7"):
            os.mkdir(os.path.join(temp, name))
            os.utime(os.path.join(temp, name), (alt, alt))
        echtes_scandir = os.scandir

        def scandir_mit_luecke(ort):
            """Wie os.scandir, aber in temp ist der erste Ordner schon weg, wenn er gemeldet wird (rmtree ruft scandir selbst auf).
            stat wirft wie unter Linux; Windows liest es sonst aus dem Verzeichnis-Cache."""
            if ort != temp:
                return echtes_scandir(ort)
            erster, *rest = sorted(echtes_scandir(ort), key=lambda e: e.name)
            os.rmdir(erster.path)
            weg = mock.Mock(path=erster.path, is_dir=mock.Mock(return_value=True), stat=mock.Mock(side_effect=FileNotFoundError))
            weg.name = erster.name
            return contextlib.nullcontext([weg, *rest])

        with mock.patch.object(pruef_design.os, "scandir", scandir_mit_luecke):
            pruef_design.alte_temp_ordner_loeschen(temp, jetzt)
        self.assertEqual(os.listdir(temp), [])

    def test_ordner_loeschen_wiederholt_unter_windows(self):
        """Hält ein eben beendeter Prozess noch Dateien (PermissionError), versucht ordner_loeschen es erneut; ohne Meldung, wenn es dann gelingt."""
        with (mock.patch.object(pruef_design.shutil, "rmtree", side_effect=[PermissionError(13, "Zugriff verweigert"), None]) as rmtree,
              mock.patch.object(pruef_design.time, "sleep"), contextlib.redirect_stdout(io.StringIO()) as aus):
            pruef_design.ordner_loeschen("x")
        self.assertEqual(rmtree.call_count, 2)
        self.assertEqual(aus.getvalue(), "")

    def test_ordner_loeschen_meldet_was_liegen_bleibt(self):
        """Bleibt der Ordner trotz aller Versuche, sagt ordner_loeschen das (sonst mischten sich alte Bilder still in die neue Runde)."""
        with (mock.patch.object(pruef_design.shutil, "rmtree", side_effect=PermissionError(13, "Zugriff verweigert")) as rmtree,
              mock.patch.object(pruef_design.time, "sleep"), contextlib.redirect_stdout(io.StringIO()) as aus):
            pruef_design.ordner_loeschen("x")
        self.assertEqual(rmtree.call_count, pruef_design.LOESCHEN_VERSUCHE)
        self.assertIn("bleibt liegen (Zugriff verweigert): x", aus.getvalue())

    def test_ordner_loeschen_fehlt_schon(self):
        """Ein Ordner, den es nicht gibt, ist kein Fehler."""
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            pruef_design.ordner_loeschen(os.path.join(tempfile.gettempdir(), "gibt-es-nicht-pruef-design"))
        self.assertEqual(aus.getvalue(), "")

    def test_fehlender_temp_ordner_bricht_nicht_ab(self):
        """Aufräumen darf die Prüfung nie verhindern: ein unlesbarer Temp-Ordner wird übergangen."""
        pruef_design.alte_temp_ordner_loeschen(os.path.join(tempfile.gettempdir(), "gibt-es-nicht-pruef-design"), time.time())


HILFE_DATEIEN = ("hilfe.js",)
ALTE_WOERTER_HILFE = {"Linux": 0, "Abgleich-Stelle": 0, "Synchronisierungs-": 0, "Dienststelle": 1}   # Wort -> erlaubte Zahl je Datei (einmal „früher: …“)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class HilfeWoerter(unittest.TestCase):
    """Die Hilfe sagt die neuen Wörter (Runde 2.1): alte Wörter nur als einmaliges „früher“, Linux gibt es nicht mehr."""

    @staticmethod
    def lesen(name):
        """Quelltext einer Hilfe-Datei unter app/web/seiten."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web", "seiten", name), encoding="utf-8") as f:
            return f.read()

    def test_alte_woerter(self):
        """Je Datei kommt jedes alte Wort höchstens so oft vor wie erlaubt."""
        for name in HILFE_DATEIEN:
            text = self.lesen(name)
            for wort, erlaubt in ALTE_WOERTER_HILFE.items():
                with self.subTest(datei=name, wort=wort):
                    self.assertLessEqual(text.count(wort), erlaubt)


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class SonderLauf(unittest.TestCase):
    """Sonder-Kombinationen (Akzente, Glas aus, Druck) melden jeden Fund einzeln (Fund D3, Runde 2.8): Ein Sammelfehler je Seite hieß ein Befund
    der Art skript, eine Ausnahme aus ERLAUBT auf eine Teilzeile verdeckte alle anderen, nach 5 Farben war der Text gekappt, und der Zustand
    fehlte unbemerkt in der Zählung."""

    def setUp(self):
        """Liest den Quelltext von pruef_design.mjs."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            self.quelle = f.read()

    def sonder_lauf(self, kombi, elemente=()):
        """Führt das Skript des Sonder-Zustands in Node aus (Seite nachgebildet: jede Messung findet einen erlaubten und einen echten Fund).
        elemente: sichtbare Elemente der nachgebildeten Seite als {"id", "className", "position", "seg"} (für die Druck-Prüfung)."""
        gemeinsam = pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/zustaende/gemeinsam.mjs").as_uri()
        probe = f"""import {{SONDER_ZUSTAND}} from {json.dumps(gemeinsam)};
globalThis.window = {{__kombi: {json.dumps(kombi)}}};
globalThis.requestAnimationFrame = f => setTimeout(f, 0);
const ELEMENTE = {json.dumps(list(elemente))}.map(e => ({{...e, getClientRects: () => [1], matches: w => w === ".seg" ? !!e.seg : w === "#blatt, [role=dialog]" && !!e.dialog}}));
globalThis.document = {{documentElement: {{dataset: {{}}}}, querySelector: () => null, querySelectorAll: w => w === "body *" ? ELEMENTE : w === "#inhalt .seg" ? ELEMENTE.filter(e => e.seg) : []}};
globalThis.getComputedStyle = e => ({{position: e.position || "static", display: "block", visibility: "visible"}});
globalThis.matchMedia = () => ({{matches: true}});
globalThis.designMessen = () => ({{tipp: ["52×32 input#a"], kontrast: ["2.1 span „x“"]}});
globalThis.designMarken = () => [];
const ablage = {{}};
globalThis.speicher = {{l: (n, s) => ablage[n] ?? s, s: (n, w) => {{ ablage[n] = w; }}}};
globalThis.GLAS_VORGABE = "an";
globalThis.darstellung = globalThis.seitenCacheLeeren = () => {{}};
globalThis.zeigen = globalThis.__ruhig = async () => true;
const lauf = new (async () => {{}}).constructor(SONDER_ZUSTAND("start")[2] + ";return '';");
console.log(JSON.stringify({{...(await lauf()), ablage}}));"""
        aus = subprocess.run([shutil.which("node"), "--input-type=module", "-e", probe],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(aus.returncode, 0, aus.stderr)
        return json.loads(aus.stdout)

    def test_glas_aus_ueber_den_schalter(self):
        """Glas aus (seit 29.11.2026 ohne Automatik): die Kombination stellt den Schalter Glaseffekt auf Aus (ho_glas), zeichnet neu und stellt danach
        den vorigen Wert wieder her. Schaltet das Glas nicht ab, ist das ein Fund (die nachgebildete Seite setzt kein data-glas)."""
        aus = self.sonder_lauf({"glasAus": True})
        self.assertEqual(aus["ablage"].get("ho_glas"), "an")
        self.assertIn(["Glas aus", "glas", "der Schalter Glaseffekt Aus schaltet das Glas nicht ab"], aus["funde"])

    def test_kombination_legt_nichts_fest(self):
        """Die Kombination legt weder Design noch Glas im Speicher fest (beides wählt die App bzw. die Person selbst)."""
        z = self.quelle[self.quelle.index("async function kombi("):]
        rumpf = z[:z.index("\n}\n")]
        self.assertNotIn("ho_glas", rumpf)
        self.assertNotIn("ho_design", rumpf)

    def test_druck_feste_leisten_und_umschalter(self):
        """Druckbild 30.11.2026: Eine feste Leiste (#neu-leiste) stand auf jeder Seite über dem Inhalt, Umschalter (.seg) auf dem Papier. Beides ist ein Fund;
        ein offener Dialog (#blatt) nicht, wer dabei druckt, will ihn sehen."""
        funde = self.sonder_lauf({"druck": True}, [{"id": "neu-leiste", "className": "", "position": "fixed"}, {"id": "", "className": "seg segmitte", "seg": True},
                                                   {"id": "inhalt", "className": "", "position": "static"},
                                                   {"id": "blatt", "className": "auf", "position": "fixed", "dialog": True}])["funde"]
        self.assertIn(["Druck", "druckbild", "steht auf jeder Seite über dem Inhalt: #neu-leiste"], funde)
        self.assertIn(["Druck", "druckbild", "Umschalter auf dem Papier: seg segmitte"], funde)
        self.assertEqual(len([f for f in funde if f[1] == "druckbild"]), 2)

    def test_druck_einzeln(self):
        """Druck: Messung mit der Art der normalen Messung, Ort „Druck“."""
        self.assertIn(["Druck", "kontrast", "2.1 span „x“"], self.sonder_lauf({"druck": True})["funde"])

    def test_zustand_meldet_jeden_fund(self):
        """zustand() meldet jeden Fund über melden() mit seiner Art (ERLAUBT wirkt nur auf ihn) und misst danach wie jeder Zustand."""
        z = self.quelle[self.quelle.index("async function zustand("):]
        z = z[:z.index("\n}\n")]
        self.assertRegex(z, r"for \(const \[wo, art, text\] of [^)]*funde[^)]*\) melden\(k, `\$\{name\} \$\{wo\}`, art, text\)")
        self.assertNotIn("MELDUNGEN_MAX", pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/zustaende/gemeinsam.mjs").read_text(encoding="utf-8"))

    def test_zaehlung_vollstaendig(self):
        """Die Zusammenfassung nennt „gemessen X von Y Zuständen“; fehlt ein Zustand ohne Grund (entfällt, Skriptfehler), ist das ein Befund."""
        self.assertIn("gemessen ${erledigt} von ${geplant} Zuständen", self.quelle)
        self.assertRegex(self.quelle, r"if \(erledigt \+ entfallen \+ gescheitert < geplant\) melden\(")


BROWSER = next((p for p in (os.environ.get("CHROME"), "C:/Program Files/Google/Chrome/Application/chrome.exe",
                            "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/chromium", "/usr/bin/google-chrome")
                if p and os.path.exists(p)), None)
# Mini-Seite: je Messung ein kaputtes (id …-kaputt) und ein heiles Beispiel; Maße wie in grundlage.css, nur der Fehler eingebaut.
MINI_SEITE = """<!doctype html><meta charset="utf-8"><style>body{margin:0;font:12px sans-serif}
#nav{display:flex;gap:8px;padding:8px} #nav a{position:relative;display:block;min-width:44px;min-height:44px;color:#000;text-decoration:none;border-radius:20px}
#nav .zahl{position:absolute;top:2px;height:14px;padding:0 4px;background:#c00;color:#fff;font-size:10px}
i{display:inline-block;border-radius:50%;background:#000}</style>
<body data-design="handy"><nav id="nav">
<a id="zahl-kaputt" href="#" style="padding:20px 8px 6px"><span class="nav-lang">Start</span><span class="zahl" style="top:20px;left:12px">3</span></a>
<a id="zahl-heil" href="#" style="padding:20px 8px 6px"><span class="nav-lang">Start</span><span class="zahl" style="left:calc(100% - 4px)">3</span></a>
<a id="pille-kaputt" href="#" style="padding:20px 1px 1px">Abwesenheit</a>
<a id="pille-heil" href="#" style="padding:20px 6px 6px">Woche</a></nav>
<div id="inhalt"><p>Punkte: <i id="rund-kaputt" style="width:10px;height:14px"></i> <i id="rund-heil" style="width:10px;height:10px"></i></p>
<p><select id="wahl-kaputt" style="width:120px"><option>Kurz</option><option>Gesetzlich versichert (§ 45 SGB V)</option></select> <select id="wahl-heil" style="width:200px"><option>Kurz</option><option>Eigener Wert</option></select></p>
<div style="position:absolute;top:60px;left:200px;width:180px"><p><button id="ueber-kaputt">Knopf</button><span style="margin-left:-30px">Darauf</span></p>
<div style="height:60px;overflow-y:auto"><p style="margin:0;padding-top:44px;height:200px">Rollt unter <button>Knopf drunter</button></p>
<div id="leiste-heil" style="position:sticky;bottom:0;background:#fff"><button>Leiste</button></div></div>
<div class="card"><p style="margin:0">Kante fest</p></div>
<div class="card" style="height:40px;overflow-y:auto;line-height:20px">Oben<br>Kante rollt<br>Unten</div>
<div class="card" style="padding:0 0 40px;line-height:20px"><div style="height:20px;overflow-y:auto">Sichtbar<br>Zweite<br>Kasten rollt</div></div>
<div style="height:60px;overflow-y:auto"><div style="height:45px"></div><select aria-label="Verdeckt" style="display:block;height:10px"><option>A</option></select><div style="height:100px"></div>
<div style="position:sticky;bottom:0;padding:0 0 16px;background:#fff"><button style="display:block;height:20px">Fest</button></div></div></div></div>
<div style="display:flex;align-items:flex-start;gap:8px">
<div id="spalte-kaputt" style="position:sticky;top:16px;max-height:calc(100vh - 32px);overflow-y:auto;width:150px"><div style="height:2000px"></div><button id="fenster-kaputt">Speichern</button></div>
<div id="spalte-heil" style="position:sticky;top:16px;max-height:calc(100vh - 200px);display:flex;flex-direction:column;width:150px">
<div style="overflow-y:auto;min-height:0"><div style="height:2000px"></div><button id="fenster-innen">Weiter unten</button></div><button id="fenster-heil">Speichern</button></div>
<button id="fenster-lang" style="margin-top:1500px">Unten auf der Seite</button></div>
<script>{MESSUNG}
document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(designMessen()).replace(/</g, "&lt;") + "</pre>");</script>"""


# Mini-Seite am Rechner (Fenster 1000 × 800) mit offenem Blatt; {RUECK} setzt die Lage der Rückgängig-Leiste. Das Blatt liegt bei 100 bis 400 px Höhe.
# Die Tabellenzeile (Spalten aus mehreren Leerzeichen) bricht in tab-kaputt um, in tab-heil nicht.
RECHNER_SEITE = """<!doctype html><meta charset="utf-8"><style>body{margin:0;font:14px sans-serif} pre{white-space:pre-wrap;font:14px monospace;margin:0}</style>
<body data-design="web"><div id="blatt" class="auf"><div id="blatt-inh" style="position:absolute;top:100px;left:100px;width:600px;height:300px">
<pre id="tab-kaputt" style="width:200px">Name    Version    Lizenz BSD oder Apache</pre>
<pre id="tab-heil" style="width:560px">Name    Version    Lizenz BSD oder Apache</pre></div></div>
<div id="rueck" style="position:fixed;height:40px;width:200px;{RUECK}">Eingebucht</div>
<script>{MESSUNG}
document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(designMessen()).replace(/</g, "&lt;") + "</pre>");</script>"""
RUECK_UEBER_BLATT, RUECK_NEBEN_BLATT = "top:120px;left:120px", "top:700px;left:0"


def mini_messen(html, fenster):
    """Misst eine Mini-Seite (html mit Platzhalter {MESSUNG}) mit design_pruefung.js in Chrome ohne Fenster (fenster „Breite,Höhe“, eigenes Profil
    im Temp-Ordner); liefert die Befunde von designMessen()."""
    quelle = pathlib.Path(pruef_design.HIER, "doku/design_pruefung.js").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="pruef-mess-", ignore_cleanup_errors=True) as ordner:   # Chrome gibt das Profil unter Last verzögert frei (WinError 145)
        seite = pathlib.Path(ordner, "mini.html")
        seite.write_text(html.replace("{MESSUNG}", quelle), encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil",
                              f"--window-size={fenster}", "--dump-dom", seite.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, aus.stderr[-500:]
    return json.loads(treffer.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


@unittest.skipIf(pruef_design is None or not BROWSER, "nur im Quellprojekt mit Chrome oder Edge")
class MessungRechner(unittest.TestCase):
    """Messungen am Rechner mit offenem Blatt: Tabellenzeile im Lizenztext und Rückgängig-Leiste über dem Blatt (22.11.2026)."""

    @classmethod
    def setUpClass(cls):
        """Misst die Seite zweimal nacheinander: Leiste über dem Blatt und daneben."""
        cls.ueber, cls.neben = (mini_messen(RECHNER_SEITE.replace("{RUECK}", lage), "1000,800") for lage in (RUECK_UEBER_BLATT, RUECK_NEBEN_BLATT))

    def test_tabellenzeile_bricht_um(self):
        """Zeile mit Spalten (zwei Lücken aus mehreren Leerzeichen) in einem Vorsatz-Text, die am Rechner umbricht: Fall vom 22.11.2026, Tabelle der
        Python-Lizenz im Stil Terminal. Dieselbe Zeile mit Platz ist kein Befund."""
        meldungen = [t for t in self.ueber.get("abgeschnitten", []) if t.startswith("Tabellenzeile bricht um")]
        self.assertTrue(any("pre#tab-kaputt" in t for t in meldungen), self.ueber)
        self.assertFalse(any("pre#tab-heil" in t for t in meldungen), self.ueber)

    def test_rueckgaengig_leiste_ueber_dem_blatt(self):
        """Leiste über dem offenen Blatt verdeckte den Titel der Rückfrage (start/frage-verwerfen, 22.11.2026); neben dem Blatt ist sie kein Befund."""
        befund = "Rückgängig-Leiste liegt über dem offenen Blatt"
        self.assertIn(befund, self.ueber.get("verdeckt", []), self.ueber)
        self.assertNotIn(befund, self.neben.get("verdeckt", []), self.neben)


@unittest.skipIf(pruef_design is None or not BROWSER, "nur im Quellprojekt mit Chrome oder Edge")
class Messung(unittest.TestCase):
    """Messungen aus design_pruefung.js an einer Mini-Seite im echten Browser (Übergabe d4ui-a, Runde 2.8 D4): Zähler an der Beschriftung,
    Text am Pillenrand der Tableiste, runde Punkte, die nicht rund sind."""

    @classmethod
    def setUpClass(cls):
        """Misst die Mini-Seite einmal und hält die Befunde."""
        cls.befunde = mini_messen(MINI_SEITE, "390,800")

    def meldet(self, art, wort):
        """True, wenn eine Meldung der Art das Wort (id des Beispiels) nennt."""
        return any(wort in t for t in self.befunde.get(art, []))

    def test_zahl_an_der_beschriftung(self):
        """Zähler näher als 4 px an der Beschriftung im selben Eintrag (übersah die Überlappungsmessung: absolut gesetzt = eigener Rahmen)."""
        self.assertTrue(self.meldet("zahl", "zahl-kaputt"), self.befunde)
        self.assertFalse(self.meldet("zahl", "zahl-heil"), self.befunde)

    def test_text_am_pillenrand(self):
        """Handy-Tableiste: Beschriftung näher als 4 px am Rand ihrer Pille."""
        self.assertTrue(self.meldet("pille", "pille-kaputt"), self.befunde)
        self.assertFalse(self.meldet("pille", "pille-heil"), self.befunde)
        self.assertFalse(self.meldet("pille", "zahl-"), self.befunde)

    def test_knopfzeile_im_fenster(self):
        """Knöpfe in einer Spalte oder Karte mit fester Lage (sticky, fixed) liegen bei Bildlauf 0 ganz im Fenster, auch ein Knopf, den ein Rollbereich
        darin erst zeigt (dann an dessen unterem Rand). Fall vom 21.11.2026: Die Tag-Spalte am Rechner (max-height: calc(100vh - 32px), Beginn rund 100 px
        tief) endete unter dem Fensterrand, Speichern war beim Öffnen nicht zu sehen; das Ganzseitenbild zeigte es nicht. Ein Knopf in gewöhnlichem
        Fluss weiter unten (fenster-lang) ist kein Befund, die Seite rollt."""
        self.assertTrue(self.meldet("fenster", "fenster-kaputt"), self.befunde)
        self.assertFalse(self.meldet("fenster", "fenster-heil"), self.befunde)
        self.assertFalse(self.meldet("fenster", "fenster-innen"), self.befunde)
        self.assertFalse(self.meldet("fenster", "fenster-lang"), self.befunde)

    def test_text_auf_knopf(self):
        """Text auf einem fremden Knopf ist ein Befund; Text, der in einem Rollbereich unter einer festen Knopfzeile (sticky) durchläuft, nicht:
        die Leiste deckt ihn ab (Monat am Rechner, 22.11.2026: Kennzahlen-Karte rollt unter Stempeluhr, Heute eintragen, Monats-PDF)."""
        self.assertTrue(self.meldet("ueberlappt", "ueber-kaputt"), self.befunde)
        for wort in ("Rollt unter", "Knopf drunter", "Leiste"):   # Text unter der Leiste, Text der Leiste auf einem Knopf darunter
            with self.subTest(wort=wort):
                self.assertFalse(any(wort in t for t in self.befunde.get("ueberlappt", [])), self.befunde)

    def test_text_am_kartenrand(self):
        """Text am unteren Kartenrand ist ein Befund, außer die Karte rollt: dann endet ihr Ausschnitt mit Absicht mitten im Inhalt
        (Kennzahlen-Karte im Monat am Rechner, die Zeile unter der festen Knopfzeile). Ebenso eine Zeile, die ein Rollbereich in der Karte verbirgt."""
        self.assertTrue(self.meldet("stoesst", "Kante fest"), self.befunde)
        self.assertFalse(self.meldet("stoesst", "Kante rollt"), self.befunde)
        self.assertFalse(self.meldet("stoesst", "Kasten rollt"), self.befunde)   # verborgene Zeile eines Rollbereichs in der Karte (Lizenztext der Hilfe, 22.11.2026)
        # Bedienelement, das unter einer festen Knopfzeile (sticky) durchrollt: der Abstand zu ihren Knöpfen ist Zufall der Rolllage, kein Befund
        # (Auswahl „Art des Tages“ unter Speichern in der Tag-Spalte, Designfund 23.11.2026)
        self.assertFalse(self.meldet("stoesst", "Verdeckt"), self.befunde)

    def test_auswahlfeld_zeigt_jeden_eintrag(self):
        """Auswahlfeld, in dem ein Eintrag neben dem Pfeil nicht ganz Platz hat (Chrome kürzt ohne Punkte, scrollWidth merkt es nicht):
        Fall vom 22.11.2026, Dienstverhältnis „Kind krank“ bei 768 px zeigte „Beamte in Bayern (§“."""
        self.assertTrue(self.meldet("abgeschnitten", "select#wahl-kaputt"), self.befunde)
        self.assertFalse(self.meldet("abgeschnitten", "select#wahl-heil"), self.befunde)

    def test_rund_ist_rund(self):
        """Element mit border-radius 50 % ist gerendert so breit wie hoch (±1 px), sonst ein Ei statt eines Punktes."""
        self.assertTrue(self.meldet("rund", "rund-kaputt"), self.befunde)
        self.assertFalse(self.meldet("rund", "rund-heil"), self.befunde)


# Mini-Seite der Regeln vom 25.11.2026 (Auftrag des Entwicklers 24.11.2026): angeschnittene Knöpfe und Symbole, zu enge Nachbartexte.
# Je Fall ein kaputtes (…-kaputt) und ein heiles Beispiel; die Achse ist SVG-Text wie im Gleitzeit-Verlauf.
REGELN_SEITE = """<!doctype html><meta charset="utf-8"><style>body{margin:0;font:12px sans-serif} .k{overflow:hidden;width:60px;height:40px;margin:8px}</style>
<body data-design="web"><div id="inhalt">
<div class="k"><button id="knopf-kaputt" style="margin-left:40px;width:40px">Ab</button></div>
<div class="k"><button id="knopf-heil" style="width:40px">Ganz</button></div>
<div class="k"><div style="height:40px"></div><button id="knopf-weg">Zu</button></div>
<div class="k" style="overflow:auto hidden;width:40px"><button id="knopf-rollt" style="width:80px">Rollt</button></div>
<div class="k" style="width:20px;height:20px"><svg id="sym-kaputt" class="ic" width="30" height="20" aria-hidden="true"><rect width="30" height="20"/></svg></div>
<div class="k"><svg id="sym-heil" class="ic" width="20" height="20" aria-hidden="true"><rect width="20" height="20"/></svg></div>
<svg width="300" height="30" style="font:12px monospace"><text id="achse-kaputt" x="0" y="20">KW 36</text><text x="33" y="20">KW 40</text>
<text id="achse-heil" x="150" y="20">KW 44</text><text x="210" y="20">KW 48</text></svg>
<div style="display:flex"><span id="flex-kaputt">Soll</span><span>Ist</span></div>
<div style="display:flex;gap:8px"><span id="flex-heil">Soll</span><span>Ist</span></div>
<p id="satz-heil">Quote <b>54,4 %</b>, <i>bisher</i></p>
<table style="table-layout:fixed;width:120px;border-spacing:0"><tr><th id="zelle-kaputt" style="overflow:hidden;width:40px;padding:0;text-align:right">Ttt</th><th style="overflow:hidden;width:40px;padding:0;text-align:left">Uuu</th>
<th id="zelle-heil" style="overflow:hidden;width:40px;padding:0;text-align:left">Vvv</th></tr></table></div>
<script>{MESSUNG}
document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(designMessen()).replace(/</g, "&lt;") + "</pre>");</script>"""


@unittest.skipIf(pruef_design is None or not BROWSER, "nur im Quellprojekt mit Chrome oder Edge")
class MessungRegeln(unittest.TestCase):
    """Angeschnittene Knöpfe und Symbole (abgeschnitten) und zu enge Nachbartexte (eng) an der Mini-Seite REGELN_SEITE."""

    @classmethod
    def setUpClass(cls):
        """Misst die Mini-Seite einmal und hält die Befunde."""
        cls.befunde = mini_messen(REGELN_SEITE, "800,600")

    def meldet(self, art, wort):
        """True, wenn eine Meldung der Art das Wort nennt."""
        return any(wort in t for t in self.befunde.get(art, []))

    def test_knopf_und_symbol_angeschnitten(self):
        """Knopf oder Symbol ragt teilweise aus einem Elternteil mit overflow hidden: ein Befund. Ganz drin, ganz draußen (gewollt verborgen)
        und in einer Achse, die rollt (overflow auto), nicht."""
        self.assertTrue(self.meldet("abgeschnitten", "button#knopf-kaputt"), self.befunde)
        self.assertTrue(self.meldet("abgeschnitten", "svg#sym-kaputt"), self.befunde)
        for heil in ("knopf-heil", "knopf-weg", "knopf-rollt", "sym-heil"):
            with self.subTest(heil=heil):
                self.assertFalse(self.meldet("abgeschnitten", heil), self.befunde)

    def test_nachbartexte_zu_eng(self):
        """Zwei Texte nebeneinander mit weniger als 2 px Abstand, auch ohne Überlappung (Achse „KW 36KW 40“), auch in Nachbarzellen einer Tabelle
        mit overflow hidden (Kopf der Jahrestabelle „HOBÜROURL“): ein Befund. Mit Abstand nicht, ebenso Teile desselben Satzes (fett, Komma direkt dahinter)."""
        self.assertTrue(self.meldet("eng", "KW 36"), self.befunde)
        self.assertTrue(self.meldet("eng", "span#flex-kaputt"), self.befunde)
        self.assertTrue(self.meldet("eng", "th#zelle-kaputt"), self.befunde)   # Nachbarzellen mit overflow hidden sind keine eigene Ebene
        for heil in ("KW 44", "KW 48", "flex-heil", "54,4", "bisher", "zelle-heil"):
            with self.subTest(heil=heil):
                self.assertFalse(self.meldet("eng", heil), self.befunde)


# Mini-Seite der Sichtung vom 26.11.2026 am Rechner (1280 × 800): {KNOEPFE} runde Kopf-Symbole in der Kopfleiste (seit D12 rechts im Titel, Platz 220 px),
# Text über dem Rand einer Kachel (die nicht abschneidet) und einer Karte (die abschneidet), „NaN“ als Text und als Feldwert. Je Fall kaputt und heil.
SICHTUNG_SEITE = """<!doctype html><meta charset="utf-8"><style>body{margin:0;font:14px sans-serif} .kopfleiste button{width:40px;height:40px;flex:none}
.kachel,.card{width:120px;margin:8px;padding:4px}</style>
<body data-design="web"><header><div class="kopfleiste" style="display:flex;flex-wrap:wrap;gap:8px;width:220px">{KNOEPFE}</div></header>
<div id="inhalt" style="margin-left:260px">
<div class="kachel"><span id="kachel-kaputt" style="white-space:nowrap">10-Stunden-Grenze um 18:30</span></div>
<div class="kachel"><span id="kachel-heil">10-Stunden-Grenze um 18:30</span></div>
<div class="card" style="overflow:hidden"><span id="karte-kaputt" style="white-space:nowrap">Soll erreicht um 16:30 heute</span></div>
<div class="card"><div style="overflow-x:auto"><span id="karte-rollt" style="white-space:nowrap">Rollt mit Absicht weit nach rechts</span></div></div>
<p id="nan-text">Saldo NaN:NaN</p><p id="nan-heil">Nancy</p>
<input id="feld-kaputt" aria-label="Beginn" value="NaN:NaN"> <input id="feld-heil" aria-label="Ende" value="20:00"></div>
<script>{MESSUNG}
document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(designMessen()).replace(/</g, "&lt;") + "</pre>");</script>"""
SCHNELL_KNOPF = '<button class="rund leiste" aria-label="Knopf {I}"></button>'


@unittest.skipIf(pruef_design is None or not BROWSER, "nur im Quellprojekt mit Chrome oder Edge")
class MessungSichtung(unittest.TestCase):
    """Fehler, die erst die Sichtung der Bilder fand (26.11.2026), an der Mini-Seite SICHTUNG_SEITE: Kopfreihe der Seitenleiste in zwei Zeilen,
    Text über den Rand einer Kachel oder Karte, „NaN“ in Text oder Feld."""

    @classmethod
    def setUpClass(cls):
        """Misst die Seite mit 5 Knöpfen (brechen um) und mit 4 (passen)."""
        cls.fuenf, cls.vier = (mini_messen(SICHTUNG_SEITE.replace("{KNOEPFE}", "".join(SCHNELL_KNOPF.replace("{I}", str(i)) for i in range(n))), "1280,800")
                               for n in (5, 4))

    def meldet(self, befunde, art, wort):
        """True, wenn eine Meldung der Art das Wort nennt."""
        return any(wort in t for t in befunde.get(art, []))

    def test_kopfreihe_der_seitenleiste_einzeilig(self):
        """Am Rechner stehen die Kopf-Symbole in einer Zeile (bis D12 die Schnell-Symbole unter dem Logo: mit der Wolke brach die Lupe in eine zweite,
        die Navigation rutschte 52 px). Bisher prüfte „Kopfleiste bricht um“ nur das Handy."""
        self.assertTrue(self.meldet(self.fuenf, "leiste", "Kopfleiste bricht um"), self.fuenf)
        self.assertFalse(self.meldet(self.vier, "leiste", "Kopfleiste bricht um"), self.vier)

    def test_text_ueber_den_kachelrand(self):
        """Text ragt über den Rand seiner Kachel (overflow visible, Kachel Heute bei 375 px: „10-Stunden-Grenze um 18:30“ lief in die Nachbarkachel)
        oder wird von einer Karte mit overflow hidden abgeschnitten. Ein Rollbereich in der Karte und Text, der umbricht, sind kein Befund."""
        self.assertTrue(self.meldet(self.vier, "abgeschnitten", "span#kachel-kaputt"), self.vier)
        self.assertTrue(self.meldet(self.vier, "abgeschnitten", "span#karte-kaputt"), self.vier)
        for heil in ("kachel-heil", "karte-rollt"):
            with self.subTest(heil=heil):
                self.assertFalse(self.meldet(self.vier, "abgeschnitten", heil), self.vier)

    def test_nan_in_text_und_feld(self):
        """„NaN“ als sichtbarer Text oder Feldwert (Einstellungen › Regeln, Kappzeit und Pausenregel zeigten „NaN:NaN“); „Nancy“ und 20:00 nicht."""
        for kaputt in ("p#nan-text", "input#feld-kaputt"):
            with self.subTest(kaputt=kaputt):
                self.assertTrue(self.meldet(self.vier, "nan", kaputt), self.vier)
        for heil in ("nan-heil", "feld-heil"):
            with self.subTest(heil=heil):
                self.assertFalse(self.meldet(self.vier, "nan", heil), self.vier)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class ChromeAnschlussAllerWerkzeuge(unittest.TestCase):
    """pruef_seiten.mjs und pruef_webapp.mjs lassen Chrome den Anschluss wählen (wie pruef_design.mjs) und lesen ihn aus einem gemeinsamen Modul."""

    def test_kein_zufallsport(self):
        for name in ("pruef_seiten", "pruef_webapp"):
            with self.subTest(name=name):
                text = pathlib.Path(pruef_design.HIER, f"werkzeuge/pruefen/{name}.mjs").read_text(encoding="utf-8")
                self.assertIn("chromeSchalter(PROFIL", text)
                self.assertIn("chromeAnschluss(PROFIL)", text)
                self.assertNotRegex(text, r"Math\.random")

    def test_gemeinsames_modul_liest_devtoolsactiveport(self):
        text = pathlib.Path(pruef_design.HIER, "werkzeuge/pruefen/chrome_anschluss.mjs").read_text(encoding="utf-8")
        self.assertIn("DevToolsActivePort", text)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class MessWurzeln(unittest.TestCase):
    """Die Messung deckt auch die Spalte „Tag daneben“ ab (Überlauf, Überlappung, Kontrast dort wurden nicht gemessen)."""

    def test_tag_daneben_ist_wurzel(self):
        text = pathlib.Path(pruef_design.HIER, "doku/design_pruefung.js").read_text(encoding="utf-8")
        self.assertIn('"#tag-daneben"', text)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class QrCodesDerZustaende(unittest.TestCase):
    """Die QR-Codes der Wiki-Zustände (zustaende/sync.mjs) sind die, die app/ausgabe/qr.py erzeugt, nur mit Beispielwerten (23.11.2026)."""

    def test_wie_qr_py(self):
        """QR_KOPPELN und QR_IPHONE gleichen qr.svg(...) zu KOPPEL_CODE bzw. IPHONE_LINK; der Link nutzt nur eine Dokumentations-Adresse."""
        from ausgabe import qr
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "werkzeuge", "pruefen", "zustaende", "sync.mjs"), encoding="utf-8") as f:
            mjs = f.read()
        wert = lambda name: re.search(rf"""export const {name} = (['"])(.*?)\1;""", mjs).group(2)   # noqa: E731
        self.assertEqual(qr.svg(wert("KOPPEL_CODE")), wert("QR_KOPPELN"))
        self.assertEqual(qr.svg(wert("IPHONE_LINK"), bezeichnung="QR-Code für das iPhone"), wert("QR_IPHONE"))
        self.assertTrue(wert("IPHONE_LINK").startswith("http://192.0.2."))


SEITEN_AUTO = {"start", "monat", "urlaub", "einstellungen", "anmeldedienst", "anmeldung"}


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class GateAuswahl(unittest.TestCase):
    """--gate (Auswahl des Entwicklers 23.11.2026 „Geändert voll + Stichprobe“): welche Seiten voll laufen; None heißt alle voll."""

    ZUSTAENDE = {"monat-tag": "monat", "urlaub-erweitert": "urlaub", "leiste-passt": "start"}

    def test_wie_erneuern_auto(self):
        """Seiten-Dateien und Zustände treffen ihre Seite, gemeinsame Dateien alle, Doku und Tests keine."""
        self.assertEqual({"monat"}, pruef_design.gate_seiten(["app/web/seiten/monat.js", "README.md"], self.ZUSTAENDE))
        self.assertIsNone(pruef_design.gate_seiten(["app/web/grundlage.css"], self.ZUSTAENDE))
        self.assertEqual(set(), pruef_design.gate_seiten(["tests/test_x.py", "doku/notiz.md"], self.ZUSTAENDE))

    def test_referenz_trifft_ihre_seite(self):
        """Eine geänderte Referenz (Bild oder Text, auch Wiki-Ausschnitt) prüft ihre Seite voll; sonst bliebe eine falsche Referenz außerhalb der
        Stichprobe ungeprüft (Befund 3 vom 23.11.2026). Eine Referenz ohne bekannten Zustand: alle voll."""
        r = "doku/design/referenz/"
        self.assertEqual({"urlaub", "start"}, pruef_design.gate_seiten([r + "web-768-hell--urlaub-erweitert.jpg", r + "web-768-hell--leiste-passt.txt"], self.ZUSTAENDE))
        self.assertEqual({"urlaub"}, pruef_design.gate_seiten([r + "web-1280-dunkel--urlaub-erweitert--wiki.jpg"], self.ZUSTAENDE))
        self.assertIsNone(pruef_design.gate_seiten([r + "web-768-hell--weg.jpg"], self.ZUSTAENDE))

    def test_versionsdatei_trifft_keine_seite(self):
        """app/urheber.py ändert sich mit jeder Version: im Gate keine Seite voll (die Fußzeile zeigt jede Seite in der Stichprobe),
        sonst liefe das Gate fast immer ganz voll (Prüfbefund 1 zu fix/gate). Andere Python-Dateien der App: weiter alle."""
        self.assertEqual(set(), pruef_design.gate_seiten(["app/urheber.py"], self.ZUSTAENDE))
        self.assertEqual({"monat"}, pruef_design.gate_seiten(["app/urheber.py", "app/web/seiten/monat.js"], self.ZUSTAENDE))
        self.assertIsNone(pruef_design.gate_seiten(["app/urheber.py", "app/kern/woche.py"], self.ZUSTAENDE))

    def test_hoechstens_acht_teile(self):
        """Im Gate höchstens GATE_TEILE Teile (8 seit Z3 14.12.2026, gemessen in doku/messwerte.md; am 23.11.2026 brach ein Teil von 8 mit einem
        Port-Fehler ab, der läuft seitdem einmal neu), eine kleinere Grenze gilt weiter."""
        self.assertEqual(pruef_design.GATE_TEILE, 8)
        self.assertEqual(pruef_design.gate_grenze(None), 8)
        self.assertEqual(pruef_design.gate_grenze(16), 8)
        self.assertEqual(pruef_design.gate_grenze(2), 2)

    def test_fortsetzen_mit_gate_bilder_hat_dieselbe_grenze(self):
        """Das Fortsetzen (release.py: --gate-bilder ohne --gate) lief am 02.12.2026 mit 8 Teilen statt der damaligen Grenze 6 (Flackern):
        jeder Lauf mit GATE_BILDER hat die Grenze des Gates, ein Lauf ohne nur HO_DESIGN_TEILE. Die Grenze ist seit Z3 (14.12.2026) 8, gemessen im
        Teillauf (doku/messwerte.md); das volle Gate mit 8 Teilen ist noch nicht gelaufen."""
        self.assertEqual(pruef_design.lauf_grenze([pruef_design.GATE_BILDER], {}), 8)
        self.assertEqual(pruef_design.lauf_grenze([pruef_design.GATE_BILDER], {"HO_DESIGN_TEILE": "16"}), 8)
        self.assertEqual(pruef_design.lauf_grenze([pruef_design.GATE_BILDER], {"HO_DESIGN_TEILE": "2"}), 2)
        self.assertIsNone(pruef_design.lauf_grenze([], {}))
        self.assertEqual(pruef_design.lauf_grenze([], {"HO_DESIGN_TEILE": "16"}), 16)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class ErneuernAuto(unittest.TestCase):
    """--erneuern auto: aus den Dateien, die seit dem letzten Release-Tag geändert sind, die Seiten, deren Referenzen neu abgelegt werden
    (Auftrag 23.11.2026 „Design-Bilder nur wo nötig“). None heißt alle Seiten, leer heißt keine."""

    def seiten(self, *dateien):
        """Seiten zu den geänderten Dateien (seiten_der_aenderungen) mit den Seiten aus SEITEN_AUTO."""
        return pruef_design.seiten_der_aenderungen(list(dateien), SEITEN_AUTO)

    def test_seiten_datei_trifft_ihre_seite(self):
        """app/web/seiten/<x>.js und .css (auch <x>_teil.*) treffen nur die Seite x."""
        self.assertEqual({"monat"}, self.seiten("app/web/seiten/monat.js"))
        self.assertEqual({"monat", "urlaub"}, self.seiten("app/web/seiten/monat_tag.css", "app/web/seiten/urlaub.js"))

    def test_zustaende_der_seite(self):
        """werkzeuge/pruefen/zustaende/<x>.mjs trifft die Zustände der Seite x; gemeinsam.mjs alle."""
        self.assertEqual({"einstellungen"}, self.seiten("werkzeuge/pruefen/zustaende/einstellungen.mjs"))
        self.assertIsNone(self.seiten("werkzeuge/pruefen/zustaende/gemeinsam.mjs"))

    def test_anmeldedienst_trifft_seine_seiten(self):
        """Python und CSS des Anmeldedienstes treffen seine Prüf-Seiten, seine Doku nichts."""
        self.assertEqual({"anmeldedienst", "anmeldung"}, self.seiten("anmeldedienst/anmeldedienst.py"))
        self.assertEqual(set(), self.seiten("anmeldedienst/README.md"))

    def test_gemeinsame_datei_trifft_alle(self):
        """Grundlage, index.html, darstellung.js, bausteine/, Python der App und das Prüfwerkzeug: alle Seiten."""
        for datei in ("app/web/grundlage.js", "app/web/grundlage.css", "app/web/index.html", "app/web/darstellung.js", "app/web/bausteine/karte.js",
                      "app/server.py", "app/kern/woche.py", "pruef_design.py", "werkzeuge/pruefen/pruef_design.mjs", "doku/design_pruefung.js",
                      "werkzeuge/bauen/wiki_bilder.py"):   # WIKI_AUSSCHNITT bestimmt die Wiki-Bilder der Prüfung
            with self.subTest(datei=datei):
                self.assertIsNone(self.seiten(datei))
        self.assertIsNone(self.seiten("app/web/seiten/monat.js", "app/web/grundlage.css"))

    def test_seite_ohne_zustand_trifft_alle(self):
        """Seiten-Datei einer Seite, die keine Zustände hat: lieber alle (wie seiten_summen)."""
        self.assertIsNone(self.seiten("app/web/seiten/neu.js"))

    def test_nur_doku_aendert_nichts(self):
        """Doku, Tests, Bauwerkzeuge, Referenzbilder selbst, Handy-Hüllen: keine Referenz wird erneuert."""
        self.assertEqual(set(), self.seiten("README.md", "DESKTOP.md", "tests/test_x.py", "doku/design/referenz/web-1280-dunkel--start.jpg",
                                            "werkzeuge/bauen/release.py", "mobil/README.md"))   # wiki_bilder.py zählt seit WIKI_AUSSCHNITT zum Prüfwerkzeug
        self.assertEqual(set(), self.seiten())

    def test_lizenz_uebersicht_trifft_alle(self):
        """app/web/lizenzen/DRITTLIZENZEN.md zeigt die Hilfe an (hilfe.js LIZENZ_UEBERSICHT): wie jede andere Datei unter app/web -> alle Seiten."""
        self.assertIsNone(self.seiten("app/web/lizenzen/DRITTLIZENZEN.md"))

    def test_argumente(self):
        """auto wird ersetzt: alle Seiten = --erneuern ohne Muster, einige = --seiten dazu (mit vorhandenem --seiten geschnitten), keine = None."""
        a = ["--erneuern", "auto", "--runde", "x"]
        self.assertEqual(["--erneuern", "--runde", "x"], pruef_design.auto_argumente(a, None))
        self.assertEqual(["--erneuern", "--runde", "x", "--seiten", "monat,urlaub"], pruef_design.auto_argumente(a, {"urlaub", "monat"}))
        self.assertIsNone(pruef_design.auto_argumente(a, set()))
        self.assertEqual(["--erneuern", "--seiten", "monat"], pruef_design.auto_argumente(["--erneuern", "auto", "--seiten", "monat,start"], {"monat", "urlaub"}))
        self.assertIsNone(pruef_design.auto_argumente(["--erneuern", "auto", "--seiten", "start"], {"monat"}))
        self.assertEqual(["--erneuern", "--seiten", "start"], pruef_design.auto_argumente(["--erneuern", "auto", "--seiten", "start"], None))


@unittest.skipIf(pruef_design is None or not shutil.which("git"), "nur im Quellprojekt mit git")
class GeaenderteDateien(unittest.TestCase):
    """geaenderte_dateien: alles, was seit dem letzten Release-Tag v* anders ist, auch nicht eingecheckt und neu (ohne .gitignore)."""

    def git(self, *befehl):
        """git im Wegwerf-Repo."""
        subprocess.run(["git", "-C", self.basis, *befehl], check=True, capture_output=True)

    def schreiben(self, name, text):
        """Datei im Wegwerf-Repo anlegen (Ordner dazu)."""
        pfad = os.path.join(self.basis, name)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)

    def setUp(self):
        """Wegwerf-Repo mit einem Commit (a.txt, b.txt, .gitignore mit build/)."""
        self.basis = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.basis, True)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        for name, text in (("a.txt", "a"), ("b.txt", "b"), (".gitignore", "build/\n")):
            self.schreiben(name, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "eins")

    def test_seit_dem_tag(self):
        """Geändert (eingecheckt oder nicht) und neu zählen, Ignoriertes nicht."""
        self.git("tag", "v20260101.0000")
        self.schreiben("b.txt", "b2")
        self.git("commit", "-qam", "zwei")
        self.schreiben("a.txt", "neu")
        self.schreiben("app/web/neu.js", "x")
        self.schreiben("build/weg.txt", "x")
        self.assertEqual(["a.txt", "app/web/neu.js", "b.txt"], pruef_design.geaenderte_dateien(self.basis))

    def test_bezug_zweig_ab_abzweig(self):
        """Mit Bezug (Zweig oder Commit) zählt nur, was seit dem Abzweig auf dieser Seite geändert ist; ohne Bezug der letzte Release-Tag;
        unbekannter Bezug: None."""
        self.git("tag", "v20260101.0000")
        self.git("branch", "neben")
        self.git("checkout", "-q", "neben")
        self.schreiben("c.txt", "c")
        self.git("add", "-A")
        self.git("commit", "-qm", "neben")
        self.git("checkout", "-q", "-")
        self.schreiben("b.txt", "b2")
        self.git("commit", "-qam", "zwei")
        stand = pruef_design.bezug_stand(self.basis, "neben")
        self.assertEqual(pruef_design.geaenderte_dateien(self.basis, stand), ["b.txt"])
        self.assertEqual(pruef_design.bezug_stand(self.basis), "v20260101.0000")
        self.assertIsNone(pruef_design.bezug_stand(self.basis, "gibtsnicht"))
        self.assertEqual(pruef_design._alter_text(self.basis, stand, "a.txt"), "a")
        self.assertIsNone(pruef_design._alter_text(self.basis, stand, "c.txt"))

    def test_ohne_tag_alle(self):
        """Ohne Release-Tag lässt sich nichts eingrenzen: None (alle Seiten)."""
        self.assertIsNone(pruef_design.geaenderte_dateien(self.basis))


# Mini-Seite am Rechner (Fenster 1000 × 800): Titel, die mitten im Wort umbrechen, und ein offenes Erklär-Fenster (popover) in einer Karte, dessen Knopf
# genau am unteren Rand der Karte dahinter endet. Fälle vom 23.11.2026: Titel „Zeit“ Buchstabe für Buchstabe; Knöpfe im Popup gegen die Karte gemessen.
EBENE_SEITE = """<!doctype html><meta charset="utf-8"><style>body{margin:0;font:16px sans-serif} h1,h2{margin:0 0 8px;font-size:20px}
.card{margin:8px;padding:16px;height:300px;background:#fff}
#pop{position:fixed;inset:auto;top:100px;left:300px;margin:0;padding:16px;border:1px solid #000;width:200px}
#pop button{display:block;height:44px;margin:0}</style>
<body data-design="web"><div id="inhalt">
<h1 id="titel-kaputt" style="width:14px;overflow-wrap:anywhere">Zeit</h1>
<h2 id="titel-heil" style="width:70px">Zeit und Urlaub</h2>
<h2 id="titel-strich" style="width:110px">Gleitzeit-Grenzen</h2>
<h2 id="titel-geviert" style="width:70px">Monat—Woche</h2>
<h2 id="titel-nullbreit" style="width:50px">Zeit\u200bkonto</h2>
<div class="card" id="karte"><p>Karte</p><span><div id="pop" popover><p>Erklärung</p><button id="pop-knopf">Schließen</button></div></span></div>
</div>
<script>{MESSUNG}
const titel = designMessen(), pop = document.getElementById("pop");
pop.showPopover();
const k = document.getElementById("karte").getBoundingClientRect(), b = document.getElementById("pop-knopf").getBoundingClientRect();
pop.style.top = (pop.getBoundingClientRect().top + k.bottom - b.bottom - 1) + "px";   // Knopf endet 1 px über dem Rand der Karte dahinter
const imPop = designMessen();
pop.style.paddingBottom = "0";   // Knopf am eigenen unteren Rand des Erklär-Fensters
document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify({titel, pop: imPop, popRand: designMessen()}).replace(/</g, "&lt;") + "</pre>");</script>"""


@unittest.skipIf(pruef_design is None or not BROWSER, "nur im Quellprojekt mit Chrome oder Edge")
class MessungEbenen(unittest.TestCase):
    """Zwei Fehlerarten, die die Messung bis 23.11.2026 nicht erkannte: Titel bricht mitten im Wort, Knopf im Popup gegen die Karte dahinter gemessen."""

    @classmethod
    def setUpClass(cls):
        """Misst die Seite einmal ohne und einmal mit offenem Erklär-Fenster."""
        befunde = mini_messen(EBENE_SEITE, "1000,800")
        cls.titel, cls.pop, cls.pop_rand = befunde["titel"], befunde["pop"], befunde["popRand"]

    def test_titel_bricht_im_wort(self):
        """h1/h2, deren Wort über zwei Zeilen läuft, ist ein Befund (umbruch); Umbruch zwischen Wörtern oder nach einem Bindestrich nicht."""
        meldungen = self.titel.get("umbruch", [])
        self.assertTrue(any("h1#titel-kaputt" in t for t in meldungen), self.titel)
        self.assertFalse(any("titel-heil" in t or "titel-strich" in t for t in meldungen), self.titel)

    def test_titel_geviertstrich_und_nullbreite(self):
        """Nach Geviertstrich (U+2014) und Nullbreiten-Leerzeichen (U+200B) darf Chrome umbrechen: kein Befund."""
        meldungen = self.titel.get("umbruch", [])
        self.assertFalse(any("titel-geviert" in t or "titel-nullbreit" in t for t in meldungen), self.titel)

    def test_knopf_im_popup_nicht_gegen_karte_dahinter(self):
        """Ein Knopf im offenen Erklär-Fenster zählt gegen das Fenster, nicht gegen die Karte, in der das Fenster im HTML steht."""
        self.assertFalse(any("pop-knopf" in t for t in self.pop.get("stoesst", [])), self.pop)

    def test_knopf_am_rand_des_popups(self):
        """Ein Knopf am eigenen unteren Rand des Erklär-Fensters ist ein Befund: das Fenster ist sein Rand."""
        self.assertTrue(any("pop-knopf" in t and "am unteren Kartenrand" in t for t in self.pop_rand.get("stoesst", [])), self.pop_rand)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class AusschnittFrisch(unittest.TestCase):
    """Wiki-Ausschnitt: __ausschnitt blendet Leisten und Nachbarn aus, nimmt den Fokus weg und setzt Marken, nachdem __vorBild schon auf zwei
    Frames gewartet hat. Ohne frischen Frame nimmt das Bild den zuletzt gezeichneten Stand (Befund 19.11.2026 bei Ganzseitenbildern). Vermutete
    Ursache der unruhigen Ränder von 5 Wiki-Ausschnitten zwischen zwei vollen Läufen (25.11.2026, einzeln nicht nachgestellt); darum wartet
    aufnehmen() nach __ausschnitt vorsorglich zwei Frames."""

    def test_zwei_frames_nach_ausschnitt(self):
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("const c = __ausschnitt(${JSON.stringify(ausschnitt)}); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); return c;", text)


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class StartAbwarten(unittest.TestCase):
    """Start eines Prüf-Dienstes abwarten (Befund 30.11.2026): Ein belegter PRUEF_PORT, der Verbindungen annimmt und nie antwortet, hielt jeden
    Abruf bis zum Kopf-Zeitlimit von undici (300 s), bis zu 500-mal. Der Block läuft hier allein in Node gegen einen stummen Anschluss."""

    ANFANG, ENDE = "// ---- Start abwarten", "// ---- Ende Start abwarten"

    def test_stummer_anschluss_endet_mit_der_frist(self):
        """Gegen einen Anschluss, der annimmt und nie antwortet, meldet bereitAbwarten nach der Frist false (nicht erst nach Minuten)."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            quelle = f.read()
        block = quelle[quelle.index(self.ANFANG):quelle.index(self.ENDE)]
        stumm = socket.socket()
        stumm.bind(("127.0.0.1", 0))
        stumm.listen(8)                                                  # nimmt an (Warteschlange), antwortet nie
        try:
            adresse = f"http://127.0.0.1:{stumm.getsockname()[1]}/health"
            probe = (f"{block}\nconst t = Date.now(); const ok = await bereitAbwarten({json.dumps(adresse)}, 1000, 20);\n"
                     "console.log(JSON.stringify([ok, Date.now() - t]));")
            aus = subprocess.run([shutil.which("node"), "--input-type=module", "-e", probe], capture_output=True, text=True, encoding="utf-8", timeout=30)
        finally:
            stumm.close()
        self.assertEqual(aus.returncode, 0, aus.stderr)
        ok, dauer = json.loads(aus.stdout)
        self.assertFalse(ok)
        self.assertLess(dauer, 5000)


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class SchalterAusnahme(unittest.TestCase):
    """Ausnahme „tipp 52×32 input“ (Entscheidung des Entwicklers 30.11.2026: auf Schalter einengen): Sie galt für jedes Eingabefeld dieser Größe.
    Jetzt nur für Haken-Felder (die Messung nennt sie mit [type=checkbox]); ein Textfeld von 52 × 32 px bleibt ein Befund."""

    def ausnahme(self):
        """Muster der Ausnahme aus ERLAUBT_ALLE in pruef_design.mjs, in Node ausgewertet. -> Prüffunktion text -> bool"""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            zeile = next(z for z in f if z.lstrip().startswith("[/tipp: 52×32"))
        texte = ["tipp: 52×32 input#einst-glas[type=checkbox] „Glas“", "tipp: 52×32 input#suche „Suche“", "tipp: 52×32 input.feld „x“"]
        aus = subprocess.run([shutil.which("node"), "-e", f"const [m] = {zeile.strip().rstrip(',')}; console.log(JSON.stringify({json.dumps(texte)}.map(t => m.test(t))));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return dict(zip(texte, json.loads(aus.stdout)))

    def test_nur_schalter(self):
        """Die Ausnahme trifft das Haken-Feld, kein Textfeld gleicher Größe."""
        treffer = self.ausnahme()
        self.assertEqual(list(treffer.values()), [True, False, False])

    def test_messung_nennt_haken_felder(self):
        """design_pruefung.js hängt nur im Befund tipp bei Haken-Feldern [type=checkbox] an (alle anderen Befundtexte bleiben, wie sie sind),
        damit die Ausnahme sie von anderen Eingabefeldern trennt."""
        with open(os.path.join(pruef_design.HIER, "doku", "design_pruefung.js"), encoding="utf-8") as f:
            quelle = f.read()
        self.assertIn('const HAKEN = "[type=checkbox]";', quelle)
        tipp = next(z for z in quelle.splitlines() if "f.tipp.push(" in z)
        self.assertIn('${kurz(e)}${e.type === "checkbox" ? HAKEN : ""}', tipp)
        kurz = next(z for z in quelle.splitlines() if z.lstrip().startswith("const kurz = "))
        self.assertNotIn("checkbox", kurz)


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class ZaehlerAusnahme(unittest.TestCase):
    """Ausnahme für die Zahl im Zähler der Urlaubsseite (input#u-anspruch, #u-uebertrag): Seit der Rand des Zählers ein Umriss nach innen ist
    (Nacharbeit Design B2, 09.12.2026), ist das Feld 2 px breiter und am Handy 2 px höher (vorher 34 × 44). Die Ausnahme gilt nur für diese
    beiden Felder in den bekannten Größen (34 oder 36 breit, 44 oder 46 hoch); andere Felder und ein Rückschritt auf kleinere Maße bleiben ein Befund."""

    def test_trifft_die_zaehler_der_urlaubsseite_in_bekannter_groesse(self):
        """Das Muster trifft #u-anspruch und #u-uebertrag in alter und neuer Größe, weder ein anderes Feld noch eine kleinere Größe."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            zeile = next(z for z in f if z.lstrip().startswith("[/tipp:") and "u-(anspruch|uebertrag)" in z)
        texte = ["tipp: 34×44 input#u-anspruch „30“", "tipp: 36×46 input#u-uebertrag „2“", "tipp: 36×46 input#suche „x“", "tipp: 20×30 input#u-anspruch „30“"]
        aus = subprocess.run([shutil.which("node"), "-e", f"const [m] = {zeile.strip().rstrip(',')}; console.log(JSON.stringify({json.dumps(texte)}.map(t => m.test(t))));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        self.assertEqual(json.loads(aus.stdout), [True, True, False, False])


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class PflichtpauseInDerRegelarbeitszeit(unittest.TestCase):
    """start/pflichtpause-vor, -nach, -blatt: Die Uhr beginnt so lange vor der festen Prüf-Uhr (pruef_design.FEST), dass die vorgetäuschte Schwelle
    PFLICHT_AB in sek Sekunden erreicht ist. Begann sie vor der Regelarbeitszeit (ab Werk 06:00), war die Zeit davor Kappzeit und das Bild unrealistisch
    (Prüfbefund 06.12.2026: Beginn 05:12 und 04:29 bei Prüf-Uhr 10:30)."""

    def test_beginn_nicht_vor_der_regelarbeitszeit(self):
        """Beginn = FEST − (PFLICHT_AB · 60 − sek) Sekunden liegt für jeden Zustand ab REGELZEIT_VORGABE[0]."""
        from daten.konfig import REGELZEIT_VORGABE
        quelle = (pathlib.Path(pruef_design.__file__).parent / "werkzeuge" / "pruefen" / "zustaende" / "start.mjs").read_text(encoding="utf-8")
        ab = int(re.search(r"const PFLICHT_AB = (\d+);", quelle).group(1))
        jetzt = pruef_design.FEST[3] * 60 + pruef_design.FEST[4]
        seks = [math.prod(int(z) for z in s.split("*")) for s in re.findall(r"\$\{PFLICHT_UM\(([-\d *]+)\)\}", quelle)]   # „42 * 60“ oder „-60“
        self.assertEqual(len(seks), 3)
        for sek in seks:
            with self.subTest(sek=sek):
                self.assertGreaterEqual(jetzt - (ab * 60 - sek) / 60, REGELZEIT_VORGABE[0])


def _zustand_quelle(datei: str, name: str) -> str:
    """Quelltext des Eintrags name in werkzeuge/pruefen/zustaende/<datei> (vom Namen bis zum nächsten Eintrag)."""
    quelle = (pathlib.Path(pruef_design.__file__).parent / "werkzeuge" / "pruefen" / "zustaende" / datei).read_text(encoding="utf-8")
    return re.search(r'\["' + re.escape(name) + r'",.*?(?=\n  \["|\n\];)', quelle, re.S).group(0)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class BrueckentageImFolgejahr(unittest.TestCase):
    """urlaub/brueckentage-top3 und -alle zeigen das Folgejahr der Prüf-Uhr: Seit 05.12.2026 zeigt die Karte nur das gezeigte Jahr und nur
    künftige Vorschläge; mit der Prüf-Uhr im November bleiben im laufenden Jahr nur wenige, sich überschneidende Vorschläge um Weihnachten
    (Befund voller Design-Lauf 06.12.2026: „nicht genau 3 oben“, „nur 4 Vorschläge“). Das Folgejahr liegt ganz in der Zukunft."""

    def test_zustaende_waehlen_das_folgejahr(self):
        """Beide Zustände setzen das Jahr der Seite auf das Jahr nach heute, bevor sie die Karte lesen."""
        for name in ("urlaub/brueckentage-top3", "urlaub/brueckentage-alle"):
            with self.subTest(name=name):
                self.assertRegex(_zustand_quelle("urlaub.mjs", name), r"URLAUB_START\(\)\} \$\{BRUECKEN_FOLGEJAHR\} \$\{BRUECKEN_KARTE\}")
        quelle = (pathlib.Path(pruef_design.__file__).parent / "werkzeuge" / "pruefen" / "zustaende" / "urlaub.mjs").read_text(encoding="utf-8")
        self.assertRegex(quelle, r"const BRUECKEN_FOLGEJAHR = `jahr = heute\.getFullYear\(\) \+ 1;.*await zeigen\(\)")

    def test_alle_prueft_monatsueberschriften(self):
        """Entscheidung des Entwicklers 06.12.2026: urlaub/brueckentage-alle prüft die Monats-Überschriften (h3.br-monat, mehr als eine,
        aufsteigend); urlaub/brueckentage-top3 prüft seit 13.12.2026 (Entscheidung des Entwicklers) 1 bis 3 oben, je Feiertag einer, mit
        geschenkten Tagen (vorher genau 3, nötigenfalls aufgefüllt)."""
        self.assertIn("h3.br-monat", _zustand_quelle("urlaub.mjs", "urlaub/brueckentage-alle"))
        top3 = _zustand_quelle("urlaub.mjs", "urlaub/brueckentage-top3")
        for muss in ("statt 1 bis 3", "Feiertag oben doppelt", "Zeile ohne geschenkte Tage"):
            self.assertIn(muss, top3)

    def test_folgejahr_der_demo_reicht(self):
        """Demo der Design-Prüfung (Samen, Prüf-Uhr): im Folgejahr mehr als 8 Vorschläge, einer über mehrere Teilstücke, 3 ohne gemeinsamen Urlaubstag."""
        from daten import demo
        from kern import bericht
        heute = datetime.date(*pruef_design.FEST[:3])
        db = vorlage.frisch()
        with mock.patch.dict(os.environ, {"HO_DEMO_SAMEN": "design-pruefung"}):
            demo.befuellen(db, heute)
        liste = bericht.brueckentage(db, heute.year + 1, heute=heute)
        self.assertGreater(len(liste), 8)
        self.assertTrue(any(" und " in v["zeitraum"] for v in liste))
        self.assertGreater(len({v["urlaub"][0][:7] for v in liste}), 1)                    # „Alle“ zeigt mehrere Monats-Überschriften
        belegt, top = set(), 0
        for v in sorted(liste, key=lambda v: v["rang"]):          # wie brueckeTop in urlaub.js
            if not belegt & set(v["urlaub"]):
                belegt |= set(v["urlaub"]); top += 1
        self.assertGreaterEqual(top, 3)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class KrankImDienstWortwahl(unittest.TestCase):
    """monat/tag-krank-im-dienst sucht die Auffüllung mit der Wortwahl der App (KD_AUFGEFUELLT in tagblatt.js, seit 06.12.2026
    „Krank im Dienst aufgefüllt“ statt „Aufgefüllt:“); mit dem alten Wort war der Zustand nie herstellbar."""

    def test_zustand_nutzt_kd_aufgefuellt(self):
        """Der Zustand prüft auf KD_AUFGEFUELLT, nicht auf das alte „Aufgefüllt:“."""
        quelle = _zustand_quelle("monat.mjs", "monat/tag-krank-im-dienst")
        self.assertIn("includes(KD_AUFGEFUELLT)", quelle)
        self.assertNotIn("Aufgefüllt:", quelle)


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class MusterWahl(unittest.TestCase):
    """--nur und --erneuern wählen mit demselben Muster (Block „Muster-Wahl“ in pruef_design.mjs). Am 15.12.2026 erneuerte
    `--nur start/anordnen-knopf --erneuern start/anordnen-knopf` nichts: --nur prüfte „<Kombination> <Zustand>“, --erneuern nur den Bildnamen,
    in dem „/“ zu „-“ wird. Jetzt gelten beide Schreibweisen für beide Schalter."""

    ANFANG, ENDE = "// ---- Muster-Wahl", "// ---- Ende Muster-Wahl"

    def setUp(self):
        """Liest den Quelltext von pruef_design.mjs."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            self.quelle = f.read()

    def rechnen(self, ausdruck):
        """Wertet ausdruck mit dem Block „Muster-Wahl“ allein in Node aus."""
        block = self.quelle[self.quelle.index(self.ANFANG):self.quelle.index(self.ENDE)]
        aus = subprocess.run([shutil.which("node"), "-e", f"{block}\nconsole.log(JSON.stringify({ausdruck}));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_beide_schreibweisen(self):
        """Zustand mit „/“, Bildname mit „-“ und der Teil ohne Seite passen; ein fremder Zustand nicht."""
        kombi, zustand = "handy-375-dunkel", "start/anordnen-knopf"
        for muster in ("start/anordnen-knopf", "start-anordnen-knopf", "anordnen-knopf", "handy-375-dunkel start/anordnen-knopf$"):
            with self.subTest(muster=muster):
                self.assertTrue(self.rechnen(f"musterPasst(new RegExp({json.dumps(muster)}), {json.dumps(kombi)}, {json.dumps(zustand)})"))
        self.assertFalse(self.rechnen(f"musterPasst(/start\\/heute/, {json.dumps(kombi)}, {json.dumps(zustand)})"))

    def test_kachel_und_wiki_name(self):
        """Mit eigenem Dateinamen (Kachel, Wiki-Ausschnitt) passt das Muster auf den Zustand oder auf diesen Namen."""
        datei = "handy-375-dunkel--start-anordnen-knopf--wiki-knopf.jpg"
        self.assertTrue(self.rechnen(f'musterPasst(/start\\/anordnen-knopf/, "handy-375-dunkel", "start/anordnen-knopf", {json.dumps(datei)})'))
        self.assertTrue(self.rechnen(f'musterPasst(/wiki-knopf/, "handy-375-dunkel", "start/anordnen-knopf", {json.dumps(datei)})'))

    def test_release_muster_wiki_wirkt_wie_vorher(self):
        """Das Release erneuert mit „-wiki-“ (wiki_bilder.NEU_AUFNEHMEN) nur Wiki-Ausschnitte: Der Zustandsname allein passt nie,
        nur der Dateiname des Ausschnitts (Prüfer-Hinweis 15.12.2026)."""
        self.assertFalse(self.rechnen('musterPasst(new RegExp("-wiki-"), "handy-375-dunkel", "start/anordnen-knopf")'))
        self.assertTrue(self.rechnen('musterPasst(new RegExp("-wiki-"), "handy-375-dunkel", "start/anordnen-knopf", "handy-375-dunkel--start-anordnen-knopf--wiki-x.jpg")'))

    def test_nur_und_erneuern_nutzen_es(self):
        """Auswahl (gewaehlt), Bild-Referenz (kachelMessen) und Wiki-Referenz (wikiAusschnitt) gehen über musterPasst, kein eigenes .test() mehr."""
        self.assertNotIn("ERNEUERN.test(", self.quelle)
        self.assertNotIn("NUR.test(", self.quelle)
        self.assertIn("musterPasst(NUR, k.name, z[0])", self.quelle)
        self.assertEqual(self.quelle.count("ERNEUERN && musterPasst(ERNEUERN, k.name, zustand,"), 2)

    def test_liste_mit_schraegstrich_und_minus(self):
        """--liste --nur wählt den Zustand in beiden Schreibweisen."""
        for muster in ("start/anordnen-knopf", "start-anordnen-knopf"):
            with self.subTest(muster=muster):
                aus = subprocess.run([shutil.which("node"), os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), "--liste", "--nur", muster],
                                     capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
                self.assertTrue(any(k["gewaehlt"] for k in json.loads(aus.stdout)["kombis"]))


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class TextMaske(unittest.TestCase):
    """Text getrennt vom Bild (Entscheidung des Entwicklers 16.12.2026): Der Bildvergleich sieht nur Layout, Farbe und Rahmen, der Text kommt als
    Text-Befund. Ein geänderter Satz gleicher Länge macht so genau einen Text-Befund statt eines Bild-Befunds je Kombination. Was das maskierte Bild
    nicht mehr zeigt (Farbe, Stärke und Schnitt der Schrift), steht im Schrift-Abdruck unter dem Text."""

    ANFANG, ENDE = "// ---- Text-Maske", "// ---- Ende Text-Maske"

    def setUp(self):
        """Liest den Quelltext von pruef_design.mjs."""
        with open(os.path.join(pruef_design.HIER, "werkzeuge/pruefen/pruef_design.mjs"), encoding="utf-8") as f:
            self.quelle = f.read()

    def rechnen(self, ausdruck):
        """Wertet ausdruck (JavaScript) mit dem Block Text-Maske aus pruef_design.mjs aus (der Block braucht nichts anderes aus der Datei)."""
        block = self.quelle[self.quelle.index(self.ANFANG):self.quelle.index(self.ENDE)]
        aus = subprocess.run([shutil.which("node"), "-e", f"{block}\nconsole.log(JSON.stringify({ausdruck}));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_maske_nur_fuer_die_glyphen(self):
        """Nur die Füllung der Schrift wird durchsichtig (-webkit-text-fill-color): Rahmen, Symbole und Unterstreichungen über currentColor, Hintergründe,
        Lage und Größe bleiben im Bild. Werte in Feldern, Platzhalter und Inhalte von ::before/::after/::marker stehen nicht in innerText und bleiben darum sichtbar."""
        css = self.rechnen("TEXT_MASKE_CSS")
        self.assertIn("-webkit-text-fill-color: transparent", css)
        for verboten in ("visibility", "opacity", "display", "font-size", "width", "height", "border", "background", "margin", "padding"):
            self.assertNotIn(verboten, css)
        self.assertNotRegex(css, r"(?<![-\w])color\s*:")                   # color träfe currentColor (Rahmen, Symbole)
        frei = css[css.index("}") + 1:]
        for wahl in ("input", "textarea", "select", "option", "::placeholder", "::before", "::after", "::marker"):
            self.assertIn(wahl, frei)
        self.assertIn("-webkit-text-fill-color: currentColor", frei)

    def test_text_mit_schrift(self):
        """Der Schrift-Abdruck steht unter einer eigenen Kopfzeile nach dem Text, ein Knoten je Zeile in Seitenfolge (Lage, Größe, Farbe, Stärke,
        Schnitt). Eine um 1 px verschobene Zeile oder eine Schrift in falscher Farbe (auch mit genug Kontrast) ändert ihn: Text-Befund statt unsichtbar
        (Gegenprobe 16.12.2026: die verschobene Zeile sah das maskierte Bild nicht)."""
        knoten = ["40 560 16px rgb(1, 2, 3) 700 normal", "40 590 11px rgb(9, 9, 9) 400 normal"]
        richtig = self.rechnen(f"textMitSchrift('Saldo\\n2:00', {json.dumps(knoten)})")
        self.assertEqual(richtig, "Saldo\n2:00\n‹Schrift› 3\n" + "\n".join(knoten))          # Format 3: Deckkraft, Zeichen- und Wortabstand, Filter am Zeilenende
        self.assertEqual(self.rechnen(f"schriftTeilen({json.dumps(richtig)})"), ["Saldo\n2:00", "\n".join(knoten), "3"])
        self.assertEqual(self.rechnen("schriftTeilen('Saldo\\n‹Schrift›\\nx')"), ["Saldo", "x", ""])           # alte Referenz ohne Format
        for falsch in (["40 561 16px rgb(1, 2, 3) 700 normal", knoten[1]], ["40 560 16px rgb(200, 0, 0) 700 normal", knoten[1]], [knoten[0], "40 590 11px rgb(9, 9, 9) 700 normal"]):
            self.assertNotEqual(self.rechnen(f"textMitSchrift('Saldo\\n2:00', {json.dumps(falsch)})"), richtig, falsch)

    def test_schrift_zusatz_deckkraft_und_abstand(self):
        """Der Schrift-Abdruck nennt die wirksame Deckkraft (Produkt der opacity des Elements und aller Vorfahren, zwei Stellen), den Zeichen- und den
        Wortabstand und die Filter des Elements und aller Vorfahren: Im maskierten Bild ist die Schrift durchsichtig, eine halb durchsichtige Zeile,
        ein Zeichen- oder Wortabstand an links stehendem Text oder ein Filter an reinem Text sah die Prüfung sonst nicht (Gegenproben 17.12.2026,
        .kw-zeit mit opacity .5, word-spacing 4px, filter: brightness(.5): 0 Befunde). Leerzeichen fallen aus dem Filter, ein Feld bleibt ein Wort."""
        self.assertEqual(self.rechnen("schriftZusatz([1, 0.5, 1], 'normal', '0px', ['none', 'none'])"), "0.5 normal 0px none")
        self.assertEqual(self.rechnen("schriftZusatz([0.7, 0.7], '1px', '4px', [])"), "0.49 1px 4px none")
        self.assertEqual(self.rechnen("schriftZusatz([], 'normal', '0px', ['brightness(0.5) blur(2px)', 'none', 'drop-shadow(rgb(0, 0, 0) 1px 1px 2px)'])"),
                         "1 normal 0px brightness(0.5)blur(2px)+drop-shadow(rgb(0,0,0)1px1px2px)")
        seite = self.quelle[self.quelle.index("window.__schriftEintraege"):self.quelle.index("window.__text =")]
        for wort in ("schriftZusatz(", "letterSpacing", "wordSpacing", "opacity", ".filter"):
            self.assertIn(wort, seite)
        self.assertIn("${schriftZusatz}", self.quelle)                     # dieselbe Funktion in der Seite wie im Test

    def test_alte_referenz_ohne_zusatz(self):
        """Referenzen eines älteren Formats flackern nicht: Der neue Abdruck wird für den Vergleich um die Felder gekürzt, die das Format der Referenz
        nicht kennt (ohne Zahl im Kopf: Deckkraft, Zeichenabstand, Wortabstand, Filter; Format 2: Wortabstand, Filter), der Kopf steht wie in der
        Referenz. Eine Referenz im aktuellen Format vergleicht alles, ein Filter ist dann ein Unterschied."""
        zeile = "span.kw-zeit 40 560 16px Inter rgb(1, 2, 3) 700 normal"
        neu = f"Saldo\n‹Schrift› 3\n{zeile} 0.5 normal 4px brightness(0.5)blur(2px)"
        alt = f"Saldo\n‹Schrift›\n{zeile}"
        self.assertEqual(self.rechnen(f"textWieReferenz({json.dumps(alt)}, {json.dumps(neu)})"), alt)
        ref2 = f"Saldo\n‹Schrift› 2\n{zeile} 0.5 normal"
        self.assertEqual(self.rechnen(f"textWieReferenz({json.dumps(ref2)}, {json.dumps(neu)})"), ref2)
        ref3 = f"Saldo\n‹Schrift› 3\n{zeile} 0.5 normal 4px none"
        self.assertEqual(self.rechnen(f"textWieReferenz({json.dumps(ref3)}, {json.dumps(neu)})"), neu)
        self.assertNotEqual(neu, ref3)
        unbekannt = f"Saldo\n‹Schrift› 9\n{zeile}"                       # unbekanntes Format: nichts kürzen, der Unterschied bleibt sichtbar
        self.assertEqual(self.rechnen(f"textWieReferenz({json.dumps(unbekannt)}, {json.dumps(neu)})"), neu)
        self.assertEqual(self.rechnen("textWieReferenz('a\\nb', 'a\\nb')"), "a\nb")          # unmaskiert: unverändert
        self.assertEqual(self.rechnen(f"textWieReferenz('Saldo\\n‹Schrift›', 'Saldo\\n‹Schrift› 3')"), "Saldo\n‹Schrift›")   # ohne Textknoten
        self.assertEqual(self.rechnen(f"textWieReferenz('Saldo\\n‹Schrift› 2', 'Saldo\\n‹Schrift› 3')"), "Saldo\n‹Schrift› 2")
        for stelle in ("function textGegen(", "if (OHNE_BILDBEFUND) { if (textAus(ref) !== "):
            rumpf = self.quelle[self.quelle.index(stelle):]
            self.assertIn("textWieReferenz(", rumpf[:rumpf.index("\n")] if stelle.startswith("if") else rumpf[:rumpf.index("\n}\n")], stelle)

    def test_maskiert_je_referenz(self):
        """Ob ein Bild maskiert verglichen wird, steht in seiner Text-Referenz (Kopf ‹Schrift›). Alte Referenzen bleiben gültig und werden wie bisher
        verglichen, bis --erneuern oder --erneuern-alles-maskiert sie umstellt; ein neues Bild ohne Referenz wird maskiert."""
        self.assertTrue(self.rechnen("maskiertNach('a\\n‹Schrift›\\nrgb(1, 2, 3) 400 normal ×1', true)"))
        self.assertFalse(self.rechnen("maskiertNach('a\\nb', true)"))
        self.assertFalse(self.rechnen("maskiertNach(null, true)"))         # Bild-Referenz ohne Text (alt): unmaskiert, --texte-anlegen bleibt gültig
        self.assertTrue(self.rechnen("maskiertNach(null, false)"))

    def test_maske_nur_im_referenz_vergleich(self):
        """aufnehmen() setzt die Maske nur auf Wunsch (zwischen __vorBild und __nachBild, auch nach einem Fehler wieder weg). Wiki-Ausschnitte (gehen
        unverändert ins Wiki), das Bild eines Befunds ohne Referenz und die Erkennbarkeits-Aufnahme bleiben unmaskiert."""
        kopf = self.quelle[self.quelle.index("async function aufnehmen("):]
        self.assertTrue(kopf.startswith("async function aufnehmen(qualitaet = BILD_QUALITAET, ausschnitt = null, name = \"\", sicht = false, maske = false)"))
        vor = self.quelle[self.quelle.index("window.__vorBild"):self.quelle.index("window.__ausschnitt =")]
        self.assertIn("maske", vor)
        self.assertIn("adoptedStyleSheets", vor)                          # ein style-Knoten verstößt gegen die CSP der App (Befund „konsole“, Probelauf 16.12.2026)
        self.assertNotIn('createElement("style")', vor)
        a = kopf[:kopf.index("\n}); }\n")]
        self.assertLess(a.index("__schriftEintraege"), a.index("await aufnahme(clip)"))   # Lage der Schrift im Moment des Bildes, nicht danach
        nach = self.quelle[self.quelle.index("window.__nachBild"):]
        self.assertIn("__maskeAus()", nach[:nach.index("\n  };")])
        wiki = self.quelle[self.quelle.index("async function wikiAusschnitt("):self.quelle.index("async function abweichung(")]
        self.assertNotIn("vergleichsBild(", wiki)
        self.assertEqual(len(re.findall(r"aufnehmen\(BILD_QUALITAET", self.quelle)), 1)   # nur in vergleichsBild: jedes Vergleichsbild mit der Maske des Bildes
        for teil in ("async function stabilPruefen(", "async function kachelMessen(", "async function ruhigAufnehmen("):
            rumpf = self.quelle[self.quelle.index(teil):]
            self.assertIn("vergleichsBild(", rumpf[:rumpf.index("\n}\n")], teil)

    def test_umstellen_nur_bei_gleichem_alten_bild(self):
        """--erneuern-alles-maskiert legt die maskierte Referenz nur ab, wenn das unmaskierte Bild und der Text der alten Referenz gleichen: Eine echte
        Abweichung bleibt ein Befund und wird nie still Referenz."""
        k = self.quelle[self.quelle.index("async function kachelMessen("):]
        k = k[:k.index("\n}\n")]
        self.assertIn("UMSTELLEN && alte[0] && !maske && !v && textAus(textRef(name)) === textBild", k.replace("existsSync(textRef(name)) && ", ""))

    def test_schalter_in_python(self):
        """--erneuern-alles-maskiert ist ein bekannter Schalter ohne Wert, geht mit --nur, nicht mit --ohne-bildbefund oder dem Gate, und ein Lauf damit
        wird nicht als geprüfter Stand gemerkt (er legt Referenzen ab wie --erneuern)."""
        self.assertEqual(pruef_design.optionen_fehler(["--erneuern-alles-maskiert"]), "")
        self.assertEqual(pruef_design.optionen_fehler(["--erneuern-alles-maskiert", "--nur", "start"]), "")
        self.assertIn("nur eines davon", pruef_design.auswahl_fehler(["--erneuern-alles-maskiert", "--ohne-bildbefund"]))
        self.assertIn("wählt selbst aus", pruef_design.auswahl_fehler(["--erneuern-alles-maskiert", pruef_design.GATE]))
        self.assertIn("--erneuern-alles-maskiert", pruef_design.NICHT_MERKEN)
        self.assertIn('hat("--erneuern-alles-maskiert")', self.quelle)
        self.assertIn("--erneuern-alles-maskiert", pruef_design.__doc__)

    def test_schrift_eigener_befund(self):
        """Text und Schrift-Abdruck werden getrennt verglichen (eigene Befundart „schrift“ bzw. „schrift-runde“): Ändern sich Satz und Schriftfarbe
        zugleich, nennt die Prüfung beides; ein reiner Textwechsel bleibt genau ein Befund „text“."""
        self.assertEqual(self.rechnen("schriftTeilen('a\\nb\\n‹Schrift›\\nx 1 2\\ny 3 4')"), ["a\nb", "x 1 2\ny 3 4", ""])
        self.assertEqual(self.rechnen("schriftTeilen('a\\nb')"), ["a\nb", "", ""])
        self.assertEqual(self.rechnen("schriftTeilen(textMitSchrift('a', []))"), ["a", "", "3"])
        g = self.quelle[self.quelle.index("function textGegen("):]
        g = g[:g.index("\n}\n")]
        self.assertIn("schriftTeilen(alt)", g)
        self.assertIn('art.replace("text", "schrift")', g)


class ZeitformatOhneSprung(unittest.TestCase):
    """T6 (19.12.2026): Der Zustand einstellungen/aussehen-zeitformat-ohne-sprung meldete im vollen Lauf unter Volllast einmal „springt um -4 px“.
    Ursache (24.12.2026, Chrome 159): Die Regel .kopfleiste:has(#zurueck.da) h1 (Titel der Unterseite 24 statt 28 px) gilt beim Messen aus dem
    Skript (getComputedStyle, getBoundingClientRect) erst nach dem nächsten Frame; bis dahin misst die Seite den Kopf 4 px zu hoch (103 statt 99 px).
    __ruhig wartet nur auf Anfragen und Zeitgeber, nie auf einen Frame: Kam unter Last der erste Frame nach dem Laden erst nach der Messung von
    scrollY, glich Chrome den kleiner gewordenen Kopf per Scroll-Anchoring aus (scrollY −4, Knopf 0). Nachgestellt ohne Last mit „da“ weg, zwei
    Frames, „da“ wieder an: genau „springt um -4 px, Knopf auf dem Schirm um 0 px, Seitenhöhe 2459 → 2455 px“."""

    def test_laden_wartet_auf_einen_frame(self):
        quelle = pathlib.Path(__file__).parent.parent.joinpath("werkzeuge", "pruefen", "pruef_design.mjs").read_text(encoding="utf-8")
        laden = quelle[quelle.index("async function laden(k, seite"):]
        laden = laden[:laden.index("}); }")]
        self.assertRegex(laden, r"await __ruhig\(\); await new Promise\(r => requestAnimationFrame\(\(\) => requestAnimationFrame\(r\)\)\); scrollTo\(0, 0\)")

    def test_meldung_nennt_knopf_und_seitenhoehe(self):
        quelle = pathlib.Path(__file__).parent.parent.joinpath("werkzeuge", "pruefen", "zustaende", "einstellungen.mjs").read_text(encoding="utf-8")
        zustand = quelle[quelle.index('["einstellungen/aussehen-zeitformat-ohne-sprung"'):]
        zustand = zustand[:zustand.index("{fokus: true}]")]
        self.assertIn("Math.abs(knopf) > 2", zustand)
        self.assertIn("Knopf auf dem Schirm um", zustand)
        self.assertIn("Seitenhöhe", zustand)


class RuhigNenntDenGrund(unittest.TestCase):
    """Durchgang 2 (25.12.2026): Der Befund „laden: Seite kommt nicht zur Ruhe“ nannte nie, worauf __ruhig wartete (offene Anfrage oder Planungs-Vorschau),
    deshalb ließ sich urlaub/elternzeit-gekuerzt unter Volllast nicht erklären. Jetzt trägt die Meldung die Adressen der offenen Anfragen."""

    QUELLE = pathlib.Path(__file__).parent.parent.joinpath("werkzeuge", "pruefen", "pruef_design.mjs").read_text(encoding="utf-8")

    def test_anfragen_werden_mit_adresse_gemerkt_und_freigegeben(self):
        self.assertIn("__offenUrl.push(url)", self.QUELLE)
        self.assertIn("__offenUrl.splice(__offenUrl.indexOf(url), 1)", self.QUELLE)

    def test_befund_traegt_den_grund(self):
        self.assertRegex(self.QUELLE, r'"laden", `Seite kommt nicht zur Ruhe \(Anfragen laufen länger als 5 s; \$\{await js\("return __ruhigGrund\(\);"\)\}\)`')

    def _grund(self, urls, vorschau_offen):
        """Führt die Zeile `window.__ruhigGrund = …` aus der Quelle mit Attrappen für Seite und Anfrageliste in Node aus und liefert den Text."""
        zeile = next(z for z in self.QUELLE.splitlines() if z.strip().startswith("window.__ruhigGrund ="))
        skript = ("const window = {}; const __offenUrl = %s; const document = {querySelector: () => %s};\n%s\nconsole.log(window.__ruhigGrund());"
                  % (json.dumps(urls), "({})" if vorschau_offen else "null", zeile.strip()))
        return subprocess.run(["node", "-e", skript], capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()

    def test_grund_nennt_adressen_und_vorschau(self):
        self.assertEqual(self._grund(["/api/a", "/api/b"], False), "offen: /api/a, /api/b")
        self.assertEqual(self._grund([], True), "Planungs-Vorschau nicht fertig")
        self.assertEqual(self._grund(["/api/a"], True), "offen: /api/a; Planungs-Vorschau nicht fertig")
        self.assertEqual(self._grund([], False), "keine offene Anfrage mehr (Zeit abgelaufen)")
