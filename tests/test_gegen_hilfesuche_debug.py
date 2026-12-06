# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, hilfesuche (unabhängig vom Team geschrieben): Suche mit Umlauten und Sonderzeichen, Trefferliste
(Zahl für Screenreader, kein Echo der Eingabe, Sprung bei gleicher Adresse), Häufige Fragen je Fassung und Modul, GitHub-Anker der Wiki-Seite,
Grenzdaten (Jahreswechsel, Schaltjahr) ohne offene Platzhalter, Muster für die Wiki-Bilder beim Release."""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
import test_gegen_hilfezu as tg  # noqa: E402
import test_hilfe as th  # noqa: E402
try:
    from werkzeuge.bauen import release, wiki_bilder  # noqa: E402
except ImportError:                      # GitHub-Kopie: Release- und Wiki-Werkzeug kommen nicht mit
    release = wiki_bilder = None

FAQ = ["faq_quote", "faq_gleittag", "faq_sync_passwort", "faq_urlaub_uebertragen", "faq_krank_dienst", "faq_kappzeit",
       "faq_geraet_wechseln", "faq_sicherung_zurueck", "faq_update", "faq_daten_loeschen"]
FAQ_SEITE = "Häufige-Fragen"
BOESE = '<img src=x onerror="alert(1)">'


def trifft(text: str, wort: str) -> bool:
    """hilfeTrifft aus hilfe.js in Node."""
    return th.in_node(f"console.log(JSON.stringify(hilfeTrifft({json.dumps(text)}, {json.dumps(wort)})));")


def github_anker(titel: str) -> str:
    """Anker, den GitHub aus einer Überschrift macht: klein, nur Buchstaben, Ziffern, Leerzeichen und Minus, Leerzeichen zu Minus."""
    return re.sub(r"[^\w\- ]", "", titel.strip().lower()).replace(" ", "-")


class SucheGrenzfaelle(unittest.TestCase):
    """hilfeTrifft: leere Eingabe, mehrere Wörter, Sonderzeichen wörtlich, Umlaute in beiden Richtungen."""

    def test_nur_leerzeichen_trifft_alles(self):
        self.assertTrue(trifft("Pause", "   "))

    def test_alle_woerter_muessen_vorkommen_reihenfolge_egal(self):
        self.assertTrue(trifft("Wie nehme ich einen Gleittag?", "gleittag nehme"))

    def test_ein_fehlendes_wort_trifft_nicht(self):
        self.assertFalse(trifft("Wie nehme ich einen Gleittag?", "gleittag urlaub"))

    def test_klammer_ist_kein_regex(self):
        self.assertTrue(trifft("Warum zählt ein Teil meiner Zeit nicht (Kappzeit)?", "(kappzeit)"))

    def test_punkt_ist_kein_platzhalter(self):
        self.assertFalse(trifft("Kappzeit", "k.ppzeit"))

    def test_umschreibung_und_umlaut_gemischt_in_zwei_woertern(self):
        self.assertTrue(trifft("Was heißt Krank im Dienst? Übersicht", "heiss übersicht"))


class TrefferlisteVerhalten(unittest.TestCase):
    """Trefferliste im Nachbild des DOM: Zahl für Screenreader, Leeren, Eingabe nie als HTML, Links nur auf vorhandene Abschnitte."""

    def test_zahl_der_treffer_passt_zur_liste(self):
        aus = tg.lauf("""tippen("kappzeit");
        const sichtbar = wurzel.querySelectorAll("#hilfe-treffer li").filter(li => !li.hidden).length;
        aus = {sichtbar, zahl: wurzel.querySelector(".hilfe-suche > p.sr").textContent};""")
        self.assertGreaterEqual(aus["sichtbar"], 2)                 # faq_kappzeit und kappzeit
        self.assertEqual(f"{aus['sichtbar']} Treffer", aus["zahl"])

    def test_leeren_nach_suche_raeumt_liste_und_zahl(self):
        aus = tg.lauf("""tippen("urlaub"); tippen("");
        aus = {weg: wurzel.querySelector("#hilfe-treffer").hidden, li: wurzel.querySelectorAll("#hilfe-treffer li").filter(li => !li.hidden).length,
               zahl: wurzel.querySelector(".hilfe-suche > p.sr").textContent};""")
        self.assertEqual({"weg": True, "li": 0, "zahl": ""}, aus)

    def test_eingabe_wird_nie_html_und_nicht_zurueckgegeben(self):
        aus = tg.lauf(f"""const vorher = wurzel.alle().length; tippen({json.dumps(BOESE)});
        aus = {{neu: wurzel.alle().length - vorher, img: wurzel.querySelectorAll("img").length, leer: wurzel.querySelector("#hilfe-leer").textContent}};""")
        self.assertEqual(0, aus["img"])
        self.assertLessEqual(aus["neu"], 0)
        self.assertNotIn("onerror", aus["leer"])
        self.assertTrue(aus["leer"].startswith("Nichts gefunden"), aus["leer"])

    def test_jeder_eintrag_zeigt_auf_einen_abschnitt_der_seite(self):
        for name, mehr in (("server", {}), ("demo", {"DEMO": {"aktiv": True}}), ("fern", {"FERN": True})):
            with self.subTest(name):
                aus = tg.lauf("""aus = {li: wurzel.querySelectorAll("#hilfe-treffer li").map(li => li.dataset.treffer),
                  d: wurzel.querySelectorAll("#hilfe-liste details.faq").map(d => d.getAttribute("data-abschnitt"))};""", **mehr)
                self.assertEqual(len(aus["li"]), len(set(aus["li"])), "doppelter Eintrag")
                self.assertEqual(sorted(aus["d"]), sorted(aus["li"]))

    def test_klick_auf_treffer_der_aktuellen_adresse_springt_selbst(self):
        aus = tg.lauf("""tippen("pause");
        const a = wurzel.querySelector('#hilfe-treffer li[data-treffer="pause"] a'); let verhindert = false;
        wurzel.querySelector("#hilfe-treffer").onclick({target: a, preventDefault() { verhindert = true; }});
        const d = wurzel.querySelector('details[data-abschnitt="pause"]');
        aus = {verhindert, feld: wurzel.querySelector("#hilfe-suche").value, offen: d.open, gruppe: d.parentElement.closest("details.hilfe-gruppe").open,
               fokus: document.activeElement === d.querySelector("summary"), liste_weg: wurzel.querySelector("#hilfe-treffer").hidden};""", HASH="#/hilfe/pause")
        self.assertEqual({"verhindert": True, "feld": "", "offen": True, "gruppe": True, "fokus": True, "liste_weg": True}, aus)

    def test_klick_auf_anderen_treffer_laesst_den_link_arbeiten(self):
        aus = tg.lauf("""tippen("pause");
        const a = wurzel.querySelector('#hilfe-treffer li[data-treffer="pause"] a'); let verhindert = false;
        wurzel.querySelector("#hilfe-treffer").onclick({target: a, preventDefault() { verhindert = true; }});
        aus = {verhindert, feld: wurzel.querySelector("#hilfe-suche").value};""", HASH="#/hilfe")
        self.assertEqual({"verhindert": False, "feld": "pause"}, aus)


class HaeufigeFragenJeFassung(unittest.TestCase):
    """Jede Frage erscheint nur, wo ihr ausführlicher Abschnitt gilt; Texte ohne offene Platzhalter, Daten im deutschen Format."""

    def faq(self, **mehr) -> list:
        """Schlüssel der Häufigen Fragen, die diese Fassung zeigt."""
        return [s for s in th.hilfe(**mehr)["schluessel"] if s.startswith("faq_")]

    def test_ab_werk_alle_zehn_in_fester_folge(self):
        self.assertEqual(FAQ, self.faq())

    def test_ueber_freigegebene_oberflaeche_ohne_daten_loeschen(self):
        self.assertNotIn("faq_daten_loeschen", self.faq(FERN=True))

    def test_demo_ohne_daten_loeschen_sonst_vollstaendig(self):
        self.assertEqual([s for s in FAQ if s != "faq_daten_loeschen"], self.faq(DEMO={"aktiv": True}))

    def test_geraet_wechseln_braucht_sync_oder_sicherung(self):
        self.assertIn("faq_geraet_wechseln", self.faq(konfig={"module_aus": ["abgleich"]}))
        self.assertIn("faq_geraet_wechseln", self.faq(konfig={"module_aus": ["sicherung"]}))
        self.assertNotIn("faq_geraet_wechseln", self.faq(konfig={"module_aus": ["abgleich", "sicherung"]}))

    def test_module_aus_nehmen_ihre_frage_mit(self):
        for modul, frage in (("gleittage", "faq_gleittag"), ("urlaub", "faq_urlaub_uebertragen"), ("krank", "faq_krank_dienst"),
                             ("abgleich", "faq_sync_passwort"), ("sicherung", "faq_sicherung_zurueck")):
            with self.subTest(modul):
                self.assertNotIn(frage, self.faq(konfig={"module_aus": [modul]}))

    def test_keine_offenen_platzhalter_an_grenzdaten(self):
        for heute, jahr in (("2026-12-31", 2026), ("2027-01-01", 2027), ("2028-02-29", 2028), ("2026-11-26", 2026)):
            for plattform in ("server", "android", "browser"):
                with self.subTest(heute=heute, plattform=plattform):
                    html = th.hilfe(plattform=plattform, HEUTE=heute, JAHR=jahr)["html"]
                    for s in self.faq(plattform=plattform, HEUTE=heute, JAHR=jahr):
                        teil = th.abschnitt(html, s)
                        self.assertNotRegex(teil, r"\{\w+\}|\[\[|\]\]", s)

    def test_daten_deutsch_nicht_iso(self):
        html = th.hilfe()["html"]
        for s in FAQ:
            with self.subTest(s):
                self.assertNotRegex(th.abschnitt(html, s), r"\b\d{4}-\d{2}-\d{2}\b")


class WikiAnker(unittest.TestCase):
    """Wiki-Ziele der Häufigen Fragen sind die GitHub-Anker der Fragetitel; die Seite steht in der Seitenleiste."""

    @classmethod
    def setUpClass(cls):
        """Liest die Wiki-Tabelle und die Titel aller Hilfe-Texte einmal für alle Tests."""
        t = th.tabellen()
        cls.wiki = t["wiki"]
        cls.titel = th.in_node("console.log(JSON.stringify(Object.fromEntries(Object.entries(HILFE_TEXTE).map(([k, v]) => [k, v.titel]))));")

    def test_anker_ist_github_anker_des_titels(self):
        for s in FAQ:
            with self.subTest(s):
                self.assertEqual(f"{FAQ_SEITE}#{github_anker(self.titel[s])}", self.wiki[s])

    def test_seitenleiste_nennt_die_seite(self):
        leiste = os.path.join(release.WIKI[0], "_Sidebar.md") if release else ""
        if not os.path.isfile(leiste):
            self.skipTest("Wiki nicht auf diesem Rechner")
        with open(leiste, encoding="utf-8") as f:
            self.assertIn(FAQ_SEITE, f.read())

    def test_wiki_seite_hat_je_frage_eine_ueberschrift_mit_dem_titel(self):
        seite = os.path.join(release.WIKI[0], FAQ_SEITE + ".md") if release else ""
        if not os.path.isfile(seite):
            self.skipTest("Wiki nicht auf diesem Rechner")
        with open(seite, encoding="utf-8") as f:
            ueber = [z.lstrip("#").strip() for z in f if z.startswith("#")]
        for s in FAQ:
            with self.subTest(s):
                self.assertIn(self.titel[s], ueber)


@unittest.skipIf(wiki_bilder is None, "Wiki-Werkzeug nicht in dieser Kopie")
class WikiBilderMuster(unittest.TestCase):
    """aufnahme_argumente: fest, ohne Doppel, nur ganze Zeilen „<Kombination> <Zustand>“."""

    def test_zweimal_gleich(self):
        self.assertEqual(wiki_bilder.aufnahme_argumente(), wiki_bilder.aufnahme_argumente())

    def test_kein_paar_doppelt(self):
        teile = wiki_bilder.aufnahme_argumente()[1][len("^(?:"):-len(")$")].split("|")
        self.assertEqual(len(teile), len(set(teile)))

    def test_nur_ganze_zeile(self):
        muster = re.compile(wiki_bilder.aufnahme_argumente()[1])
        a = next(iter(wiki_bilder.WIKI_AUSSCHNITT.values()))
        name = f"{wiki_bilder.GERAETE[a['geraet']]} {a['zustand']}"
        self.assertFalse(muster.search("x" + name))
        self.assertFalse(muster.search(name + " "))

    def test_nicht_im_wiki_nicht_gewaehlt(self):
        muster = re.compile(wiki_bilder.aufnahme_argumente()[1])
        self.assertFalse(muster.search(f"{wiki_bilder.GERAETE['handy']} gibt-es/nicht"))


if __name__ == "__main__":
    unittest.main()
