# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, hilfesuche: Suche der Hilfe mit Umlauten, Trefferliste mit Tiefenlink und „Nichts gefunden“; Gruppe „Häufige Fragen“
mit zehn Fragen und eigener Wiki-Seite; Wiki-Bilder bei jedem Release neu aufnehmen, wo sich ihr Prüf-Zustand gegen die Referenz geändert hat."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
import test_gegen_hilfezu as tg  # noqa: E402  (Nachbild des DOM; als Modul, damit seine Tests hier nicht doppelt laufen)
import test_hilfe as th  # noqa: E402
try:
    from werkzeuge.bauen import release, wiki_bilder  # noqa: E402
except ImportError:                      # GitHub-Kopie: Release- und Wiki-Werkzeug kommen nicht mit
    release = wiki_bilder = None

FAQ_GRUPPE = "haeufige_fragen"
FAQ_TITEL = "Häufige Fragen"
FAQ_SEITE = "Häufige-Fragen"
FAQ_ZAHL = 10
NICHTS = "Nichts gefunden"
PRUEF_DESIGN = os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_design.mjs")


def trifft(text: str, wort: str) -> bool:
    """hilfeTrifft(text, wort) aus hilfe.js."""
    return th.in_node(f"console.log(JSON.stringify(hilfeTrifft({json.dumps(text)}, {json.dumps(wort)})));")


def nach_suche(wort: str) -> dict:
    """Zeichnet die Hilfe ins Nachbild, tippt wort und liefert Trefferliste (versteckt, Links der sichtbaren Einträge), sichtbare Abschnitte und Statuszeile."""
    return tg.lauf(f"""tippen({json.dumps(wort)});
    const liste = wurzel.querySelector("#hilfe-treffer");
    aus = {{liste_weg: liste.hidden, links: liste.querySelectorAll("li").filter(li => !li.hidden).map(li => li.querySelector("a").getAttribute("href")),
      sichtbar: lage(wurzel).flatMap(g => g.abschnitte).filter(a => !a.weg).map(a => a.s), leer: wurzel.querySelector("#hilfe-leer").textContent}};""")


class SucheUmlaute(unittest.TestCase):
    """Groß und klein egal, dazu Umlaute: „ue“, „u“ und „ü“ finden dasselbe, „ss“ findet „ß“."""

    def test_ue_und_u_finden_ue(self):
        self.assertTrue(trifft("Was zeigt die Übersicht?", "uebersicht"))
        self.assertTrue(trifft("Was zeigt die Übersicht?", "ubersicht"))
        self.assertTrue(trifft("Was zeigt die Übersicht?", "ÜBERSICHT"))

    def test_umlaut_im_wort_findet_umschreibung(self):
        self.assertTrue(trifft("Uebertrag ins neue Jahr", "übertrag"))

    def test_ss_findet_eszett(self):
        self.assertTrue(trifft("Was heißt Krank im Dienst?", "heiss"))

    def test_anderes_wort_trifft_nicht(self):
        self.assertFalse(trifft("Was zeigt die Übersicht?", "urlaub"))


class Trefferliste(unittest.TestCase):
    """Über den Gruppen eine Liste der Treffer mit Tiefenlink #/hilfe/<schlüssel>; ohne Treffer „Nichts gefunden“."""

    def test_feld_und_liste_im_html(self):
        html = th.hilfe()["html"]
        self.assertRegex(html, r'<input type="search" id="hilfe-suche"[^>]* aria-controls="hilfe-treffer"')
        self.assertRegex(html, r'<nav id="hilfe-treffer" class="hilfe-treffer" aria-label="[^"]+" hidden>')
        self.assertLess(html.index('id="hilfe-treffer"'), html.index('class="hilfe-gruppe"'))
        self.assertIn('<li data-treffer="pause" hidden><a href="#/hilfe/pause">', html)

    def test_suche_zeigt_genau_die_treffer_als_links(self):
        aus = nach_suche("urlaub")
        self.assertFalse(aus["liste_weg"])
        self.assertTrue(aus["links"])
        self.assertEqual(aus["links"], [f"#/hilfe/{s}" for s in aus["sichtbar"]])
        self.assertEqual("", aus["leer"])

    def test_ohne_treffer_nichts_gefunden(self):
        aus = nach_suche("xyzq")
        self.assertTrue(aus["liste_weg"])
        self.assertEqual([], aus["links"])
        self.assertTrue(aus["leer"].startswith(NICHTS), aus["leer"])

    def test_leeres_wort_ohne_liste(self):
        aus = nach_suche("")
        self.assertTrue(aus["liste_weg"])
        self.assertEqual("", aus["leer"])

    def test_css_liste_44_px(self):
        css = th.webtext.lesen("seiten/hilfe.css")
        self.assertRegex(css, r"\.hilfe-treffer a\{[^}]*min-height:44px")


class HaeufigeFragen(unittest.TestCase):
    """Gruppe „Häufige Fragen“ mit zehn kurzen Fragen, jede mit Wiki-Ziel auf der Seite Häufige-Fragen."""

    @classmethod
    def setUpClass(cls):
        """Liest die Tabellen der Hilfe und daraus die Gruppe „Häufige Fragen“ einmal für alle Tests."""
        cls.t = th.tabellen()
        cls.gruppe = next((g for g in cls.t["gruppen"] if g[0] == FAQ_GRUPPE), None)

    def test_gruppe_mit_zehn_fragen(self):
        self.assertIsNotNone(self.gruppe)
        self.assertEqual(FAQ_TITEL, self.gruppe[1])
        self.assertEqual(FAQ_ZAHL, len(self.gruppe[2]))

    def test_wiki_ziel_auf_eigener_seite(self):
        for s in self.gruppe[2]:
            with self.subTest(s):
                self.assertTrue(self.t["wiki"][s].startswith(FAQ_SEITE + "#"), self.t["wiki"][s])

    def test_alle_zehn_themen(self):
        html = th.hilfe(plattform="android")["html"]
        teil = html.split(f'data-gruppe="{FAQ_GRUPPE}"')[1].split('<details class="hilfe-gruppe"')[0]
        for wort in ("Quote", "Gleittag", "Sync-Passwort", "Resturlaub", "Krank im Dienst", "Kappzeit", "neues Gerät", "Sicherung", "neue Version", "Daten"):
            with self.subTest(wort):
                self.assertIn(wort, teil)

    def test_zahl_und_einheit_ohne_umbruch(self):
        # Design-Befund umbruch bei 768 px: „<b>20</b> Gleittage“ bricht zwischen Zahl und Wort um
        html = th.hilfe(plattform="android")["html"]
        teil = html.split(f'data-gruppe="{FAQ_GRUPPE}"')[1].split('<details class="hilfe-gruppe"')[0]
        self.assertIn("Gleittag", teil)
        self.assertNotRegex(teil, r"\d</b>\s+Gleittage")

    def test_wiki_seite_hat_jeden_anker(self):
        seite = os.path.join(release.WIKI[0], FAQ_SEITE + ".md") if release else ""
        if not os.path.isfile(seite):
            self.skipTest("Wiki nicht auf diesem Rechner")
        with open(seite, encoding="utf-8") as f:
            anker = {re.sub(r"[^\w\- ]", "", z.lstrip("#").strip().lower()).replace(" ", "-") for z in f if z.startswith("#")}
        for s in self.gruppe[2]:
            with self.subTest(s):
                self.assertIn(self.t["wiki"][s].split("#")[1], anker)


@unittest.skipIf(wiki_bilder is None, "Wiki-Werkzeug nicht in dieser Kopie")
class WikiBilderNeuAufnehmen(unittest.TestCase):
    """Release: vor dem Kopieren ins Wiki nimmt die Design-Prüfung die Wiki-Ausschnitte neu auf (nur Zustände mit Wiki-Bild, nur ihre Kombination);
    eine Referenz ändert sie nur bei sichtbarer Abweichung (pruef_design.mjs, wikiAusschnitt)."""

    def test_argumente(self):
        argv = wiki_bilder.aufnahme_argumente()
        self.assertEqual(["--nur", "--erneuern", "--ohne-bezug"], [a for a in argv if a.startswith("--")])
        self.assertEqual(wiki_bilder.NEU_AUFNEHMEN, argv[argv.index("--erneuern") + 1])
        self.assertFalse(wiki_bilder.NEU_AUFNEHMEN.startswith("--"))   # sonst läse pruef_design es als eigenen Schalter

    def test_muster_trifft_nur_wiki_zustaende_in_ihrer_kombination(self):
        muster = re.compile(wiki_bilder.aufnahme_argumente()[1])
        a = wiki_bilder.WIKI_AUSSCHNITT["hilfe-suchen"]
        self.assertTrue(muster.search(f"{wiki_bilder.GERAETE[a['geraet']]} {a['zustand']}"))
        self.assertFalse(muster.search(f"web-1280-hell {a['zustand']}"))
        self.assertFalse(muster.search(f"{wiki_bilder.GERAETE[a['geraet']]} {a['zustand']}-anders"))
        for name, b in wiki_bilder.WIKI_AUSSCHNITT.items():
            with self.subTest(name):
                self.assertTrue(muster.search(f"{wiki_bilder.GERAETE[b['geraet']]} {b['zustand']}"))

    def test_erneuert_nur_wiki_ausschnitte(self):
        neu = re.compile(wiki_bilder.NEU_AUFNEHMEN)
        for name in wiki_bilder.WIKI_AUSSCHNITT:
            with self.subTest(name):
                datei = os.path.basename(wiki_bilder.quelle(name))
                self.assertTrue(neu.search(datei))
                self.assertFalse(neu.search(datei.split(wiki_bilder.AUSSCHNITT)[0] + ".jpg"))

    @unittest.skipUnless(shutil.which("node") and os.path.isfile(PRUEF_DESIGN), "ohne Node")
    def test_muster_passt_auf_echte_namen(self):
        """Jeder Wiki-Zustand ist mit dem Muster in pruef_design.mjs auswählbar (Name „<Kombination> <Zustand>“ wie in gewaehlt())."""
        liste = json.loads(subprocess.run([shutil.which("node"), PRUEF_DESIGN, "--liste", "--nur", wiki_bilder.aufnahme_argumente()[1]],
                                          capture_output=True, text=True, encoding="utf-8", timeout=120, check=True).stdout)
        self.assertEqual(sorted(set(wiki_bilder.GERAETE.values())), sorted(k["name"] for k in liste["kombis"]))

    @staticmethod
    def texte(umgebung: dict) -> list:
        """Beschreibungen der Schritte von release.lokal unter der Umgebung (Notiz gesetzt wie nach notiz_pruefen)."""
        with mock.patch.object(release, "NOTIZ", [os.path.abspath(__file__)]), mock.patch.dict(os.environ, umgebung):
            return [t for t, _ in release.lokal("20261129.1200", [], "x", {o: "" for o, _, _ in release.ZIELE}, set())]

    def test_release_nimmt_vor_dem_kopieren_auf(self):
        texte = self.texte({release.SCHALTER_WIKI_BILDER: ""})
        auf = [i for i, t in enumerate(texte) if "pruef_design.py" in t and wiki_bilder.NEU_AUFNEHMEN in t]
        kopie = next(i for i, t in enumerate(texte) if "wiki_bilder.py" in t)
        self.assertEqual(1, len(auf), texte)
        self.assertLess(auf[0], kopie)

    def test_neu_aufnehmen_abschaltbar(self):
        """WIKI_BILDER=aus: kein Neu-Aufnehmen (kein stilles Überschreiben), das Kopieren der Referenzbilder bleibt."""
        texte = self.texte({release.SCHALTER_WIKI_BILDER: release.AUS})
        self.assertFalse([t for t in texte if wiki_bilder.NEU_AUFNEHMEN in t], texte)
        self.assertTrue([t for t in texte if "wiki_bilder.py" in t])


if __name__ == "__main__":
    unittest.main()
