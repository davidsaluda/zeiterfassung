# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""UX-Prüfung 05.12.2026, Punkte 2 und 15 (Punkte 3 und 4: test_leiste_2911, test_gegen_pdfbericht_debug, test_gehen_erinnerung_android).

P2  Urlaub: „Urlaub planen“ steht als Knopf in der Karte „Erholungsurlaub“ (vorher erst unter den Brückentagen, am Handy bei y = 3.616 px);
    unter den 3 besten Brückentagen ist „Alle Vorschläge“ eingeklappt (<details>), der Zustand gilt auf diesem Gerät weiter.
P15 Seite Tag, leerer Tag: ein Hauptknopf „Heute eintragen“ in der Leerkarte, daneben „Stempeluhr“ (andere Funktion); „+ neuer Eintrag“ und
    „Bearbeiten“, die dasselbe Formular öffnen, erst, wenn es Einträge gibt.
Die Bauer laufen in Node mit den echten Funktionen, Seiten-Umgebung als Attrappe."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def _zeile(js: str, anfang: str) -> str:
    """Die einzeilige Festlegung in js, die mit anfang beginnt."""
    return next(z for z in js.splitlines() if z.startswith(anfang))


def node(programm: list) -> object:
    """Führt die Zeilen programm in Node aus; die letzte gibt ihr Ergebnis mit console.log(JSON.stringify(…)) aus. Rückgabe: das Ergebnis."""
    lauf = subprocess.run(["node", "-"], input="\n".join(programm), capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


GRUND = ["const kl = (n, ...a) => `data-klick=\"${n}\"`; const md = n => ` data-modul=\"${n}\"`; const sym = () => '<svg></svg>';",
         _zeile(lesen("grundlage.js"), "const esc "), _zeile(lesen("grundlage.js"), "const leerHtml "),
         _zeile(lesen("grundlage.js"), "const karteMitTitel "), _zeile(lesen("grundlage.js"), "const MONATE ")]


def bruecken(liste: list, offen: str = "", planung: bool = True) -> str:
    """HTML von brueckenKarte(2027, liste); offen: gemerkter Wert von „Alle Vorschläge“ (ho_bruecken_alle) im Speicher des Geräts."""
    js = lesen("seiten/urlaub.js")
    return node(GRUND + [
        f"const speicher = {{l: (k, v) => k === 'ho_bruecken_alle' ? {json.dumps(offen)} : v, s() {{}}}};",
        f"const modulAn = () => {json.dumps(planung)}, artAn = () => true;",
        *[_zeile(js, f"const {n} ") for n in ("BRUECKE_TOP", "BRUECKE_ALLE", "BRUECKE_STERNE_MAX", "BRUECKE_STATUS")],
        *[block(js, f"function {n}(") for n in ("brueckenKarte", "brueckeTop", "brueckeMonate", "brueckeZeile")],
        f"console.log(JSON.stringify(brueckenKarte(2027, {json.dumps(liste)})));"])


def _vorschlag(tag: str, rang: int) -> dict:
    """Ein Vorschlag wie GET /urlaub/<J> (Feld brueckentage) mit einem Urlaubstag am tag."""
    return {"urlaub": [tag], "von": tag, "bis": tag, "tage": 1, "frei": 4, "name": f"Fest {tag}", "zeitraum": tag, "sterne": 3, "rang": rang, "status": "offen"}


VORSCHLAEGE = [_vorschlag(f"2027-0{m}-07", m) for m in range(3, 8)]     # fünf ohne gemeinsamen Urlaubstag: 3 oben, alle unter „Alle 5 Vorschläge“


@MIT_NODE
class BrueckentageEingeklappt(unittest.TestCase):
    """P2 in der Fassung vom 05.12.2026 (Entscheidung des Entwicklers): oben die 3 besten, die lange Liste „Alle Vorschläge“ ab Werk eingeklappt;
    aufgeklappt bleibt sie, wenn das Gerät es sich gemerkt hat."""

    def test_ab_werk_nur_top_drei_offen(self):
        """Ab Werk stehen 3 Vorschläge oben, „Alle 5 Vorschläge“ ist ein geschlossenes <details> mit data-merken."""
        oben, alle = bruecken(VORSCHLAEGE).split("<details")
        self.assertEqual(oben.count('class="zeile bruecke"'), 3)
        self.assertIn(' class="auf br-alle" data-merken="ho_bruecken_alle"><summary>Alle 5 Vorschläge</summary>', alle)

    def test_gemerkt_offen(self):
        """Hat sich das Gerät „offen“ gemerkt, steht <details> mit open."""
        self.assertIn('<details class="auf br-alle" data-merken="ho_bruecken_alle" open>', bruecken(VORSCHLAEGE, "1"))

    def test_ohne_planung_keine_knoepfe(self):
        """Ohne Modul Urlaubsplanung sind die Vorschläge keine Knöpfe."""
        html = bruecken(VORSCHLAEGE, planung=False)
        self.assertIn("Alle 5 Vorschläge", html)
        self.assertNotIn("<button", html)

    def test_leer_ohne_abschnitt(self):
        """Ohne Vorschläge kein <details>, nur der Satz „Keine Brückentage mehr“."""
        html = bruecken([])
        self.assertNotIn("<details", html)
        self.assertIn("Keine Brückentage mehr in 2027.", html)

    def test_zustand_eine_loesung(self):
        """Gemerkt wird nur über data-merken (anlauf.js), keine zweite Einklapp-Logik in urlaubBinden."""
        js = lesen("seiten/urlaub.js")
        self.assertNotIn("ontoggle", block(js, "function urlaubBinden("))
        self.assertNotIn("ho_bruecken_offen", js)

    def test_planen_gleich_gebunden(self):
        """„Urlaub planen“ wirkt sofort, auch wenn die Urlaubsplanung darunter noch lädt oder nicht lädt."""
        self.assertIn('querySelectorAll(".pl-neu")', block(lesen("seiten/urlaub.js"), "function urlaubBinden("))


class UrlaubPlanenOben(unittest.TestCase):
    """P2: Knopf „Urlaub planen“ in der Karte Erholungsurlaub (beide Ansichten), nicht mehr in der Karte „Geplant“ unten."""

    def setUp(self):
        """Liest urlaub.js."""
        self.js = lesen("seiten/urlaub.js")

    def test_in_der_karte_erholungsurlaub(self):
        """Der Knopf steht in beiden Ansichten (einfach, erweitert) in der Karte Erholungsurlaub."""
        karten = block(self.js, "async function urlaubKarten(")
        self.assertEqual(karten.count("planenKnopf(jahr)"), 2)
        einfach = karten[karten.index('"ur-tage-t"'):karten.index('"ur-gleit-t"')]
        self.assertIn("planenKnopf(jahr)", einfach)
        erweitert = karten[karten.index('"ur-erh-t"'):karten.rindex('"ur-fam-t"')]
        self.assertIn("planenKnopf(jahr)", erweitert)

    def test_knopf_nur_mit_planung(self):
        """planenKnopf zeigt „Urlaub planen“ (.pl-neu) nur mit dem Modul Urlaubsplanung und nicht in vergangenen Jahren (das Blatt plant ab heute)."""
        knopf = block(self.js, "const planenKnopf")
        self.assertIn('modulAn("planung") && j >= +planHeute().slice(0, 4)', knopf)
        self.assertIn("pl-neu", knopf)
        self.assertIn("Urlaub planen", knopf)

    def test_geplant_ohne_zweiten_knopf(self):
        """Die Liste „Geplant“ (seitePlanung) hat keinen zweiten Knopf „Urlaub planen“."""
        self.assertNotIn("pl-neu\">", block(self.js, "async function seitePlanung("))

    def test_link_planung_zum_knopf(self):
        """Links aus „Zu tun“ (#/urlaub/planung, auch mit Jahr #/urlaub/<J>/planung) scrollen zum Knopf „Urlaub planen“ und fokussieren ihn, nicht zur Liste „Geplant“."""
        seite = block(self.js, "async function seiteUrlaub(")
        self.assertIn('if (hashTeile().at(-1) === "planung") planenZeigen();', seite)
        self.assertNotIn("ziel.scrollIntoView", seite)
        zeigen = block(self.js, "function planenZeigen(")
        self.assertIn('$("#inhalt .pl-neu")', zeigen)
        self.assertRegex(zeigen, r'scrollIntoView\(\{block: "center"\}\);\s*\w+\?\.focus\(\)')

    def test_link_planung_nur_bei_ankunft(self):
        """Nur beim Ankommen auf #/urlaub/planung (Laden oder Adresswechsel), nicht bei jedem Neuzeichnen nach Speichern: sonst springt der Fokus.
        Die Merkung hängt am Verlaufseintrag; Seiten-Dateien führen beim Laden nichts aus (kein Listener auf oberster Ebene)."""
        self.assertNotIn("hashchange", self.js)
        self.assertNotIn("planungAnspringen", self.js)
        zeigen = block(self.js, "function planenZeigen(")
        self.assertIn("if (history.state?.planungGezeigt) return;", zeigen)
        self.assertIn('history.replaceState({...history.state, planungGezeigt: true}, "");', zeigen)


def tag_seite(eintraege: bool, heute: bool = True, daneben: bool = False) -> str:
    """HTML von seiteTag() für einen Tag ohne bzw. mit Eintrag (heute oder ein anderer Tag); alles außer der Seite selbst ist Attrappe."""
    tagblatt = lesen("bausteine/tagblatt.js")
    tag = {"datum": "2026-12-03", "wt": "Do", "ho": "02:00" if eintraege else "", "dst": "", "art": "", "notiz": "", "kappzeit_min": 0}
    return node(GRUND + [
        "let tagLiveStand = null; const window = {};",
        f"const zeitAnkommen = () => '2026-12-03', zeitHeuteIso = () => {json.dumps('2026-12-03' if heute else '2026-12-04')};",
        "const kwJahr = () => [2026, 49], isoZuDatum = d => d, zeitParameter = () => ({}), hashTeile = () => [];",
        f"const api = async () => ({{tage: [{json.dumps(tag)}], familientage_aktiv: false}}), gleitzeitVerlauf = async () => '';",
        f"const zeitDaneben = () => {json.dumps(daneben)}, alterTagHinweis = () => '', stempelHeute = () => false, saldoKlasse = () => '';",
        "const kopfHtml = () => '<kopf></kopf>', tagKarteHtml = () => '<karte></karte>', tagZeileHtml = () => '<zeile></zeile>', tagEintraegeHtml = () => '';",
        "const pausenleisteHtml = () => '';",                        # Leiste der Pausen (bausteine/pausenleiste.js) prüft test_pausen_aufschluesselung
        _zeile(tagblatt, "const tagHatEintrag "), _zeile(tagblatt, "const LEER_HEUTE "), block(tagblatt, "function zeitLeerHtml("),
        _zeile(tagblatt, "const eintragNeuHtml "), lesen("seiten/tag.js"),
        "seiteTag().then(h => console.log(JSON.stringify(h)));"])


def knoepfe(html: str) -> list:
    """Aktionen (data-klick) aller Knöpfe in der Reihenfolge der Seite."""
    return re.findall(r'<button[^>]*data-klick="(\w+)"', html)


def leerkarte(html: str) -> str:
    """Die Leerkarte „Noch nichts eingetragen“ aus dem HTML der Seite (leer, wenn es keine gibt)."""
    return html[html.index("zeit-leer"):html.index("<karte>")] if "zeit-leer" in html else ""


@MIT_NODE
class LeererTag(unittest.TestCase):
    """P15: leerer Tag mit einem Hauptknopf und der Stempeluhr in der Leerkarte; „+ neuer Eintrag“ und „Bearbeiten“ blendet monat.css aus,
    solange die Leerkarte steht (Kommen entfernt sie ohne Neuzeichnen, dann sind beide wieder da); mit Einträgen wie bisher."""

    def test_heute_leer_zwei_knoepfe(self):
        """Heute leer: Leerkarte mit „Heute eintragen“ und „Stempeluhr“."""
        leer = leerkarte(tag_seite(False))
        self.assertEqual(knoepfe(leer), ["eintragNeu", "stempelBlatt"])
        self.assertIn('class="prim" data-klick="eintragNeu">Heute eintragen</button><button data-modul="stempel" data-klick="stempelBlatt">Stempeluhr</button>', leer)

    def test_anderer_tag_leer_ein_knopf(self):
        """Anderer Tag leer: Leerkarte nur mit dem Knopf zum Eintragen."""
        self.assertEqual(knoepfe(leerkarte(tag_seite(False, heute=False))), ["eintragNeu"])

    def test_doppelte_wege_ausgeblendet(self):
        """Ohne Leerkarte steht die Regel nicht an: sie hängt an .zeit-leer im Inhalt."""
        css = lesen("seiten/monat.css")
        self.assertIn("#inhalt:has(.zeit-leer) :is(.eintrag-neu,#tag-knoepfe){display:none}", css)
        html = tag_seite(False)
        self.assertIn('class="leise eintrag-neu"', html)            # bleibt im Dokument für die Zeit nach Kommen
        self.assertIn('id="tag-knoepfe"', html)

    def test_mit_eintraegen_wie_bisher(self):
        """Mit Einträgen keine Leerkarte, Knöpfe „+ neuer Eintrag“, „Bearbeiten“ und „Stempeluhr“ wie bisher."""
        html = tag_seite(True)
        self.assertEqual(leerkarte(html), "")
        self.assertEqual(knoepfe(html), ["eintragNeu", "tagBearbeiten", "stempelBlatt"])
        self.assertIn("+ neuer Eintrag", html)

    def test_am_rechner_leer(self):
        """Am Rechner steht das Formular daneben (ohne Knopfzeile): die Leerkarte ebenso mit Eintragen und Stempeluhr."""
        html = tag_seite(False, daneben=True)
        self.assertEqual(knoepfe(leerkarte(html)), ["eintragNeu", "stempelBlatt"])
        self.assertNotIn("tag-knoepfe", html)

    def test_woche_unveraendert(self):
        """Die Leerkarte der Woche bleibt ein Knopf (ohne zweiten Knopf kein Rahmen .knoepfe)."""
        html = node(GRUND + ["const stempelHeute = () => false;", _zeile(lesen("bausteine/tagblatt.js"), "const tagHatEintrag "),
                             _zeile(lesen("bausteine/tagblatt.js"), "const LEER_HEUTE "), block(lesen("bausteine/tagblatt.js"), "function zeitLeerHtml("),
                             "console.log(JSON.stringify(zeitLeerHtml([{datum: '2026-12-03'}], '2026-12-03', '2026-12-03')));"])
        self.assertNotIn("knoepfe", html)
        self.assertEqual(knoepfe(html), ["eintragNeu"])



class HeuteKartePflichtHinweis(unittest.TestCase):
    """Nach Merge pausen (05.12.2026): In der Karte Heute stehen erst die Knöpfe (Gehen, Pause, …), darunter der Hinweis zur Pflichtpause."""

    def test_hinweis_unter_den_knoepfen(self):
        """heuteKarte setzt pflichtHinweisHtml nach der Knopfreihe, heuteLage nicht mehr davor."""
        js = lesen("seiten/start.js")
        karte = block(js, "function heuteKarte(")
        self.assertIn("pflichtHinweisHtml(", karte)
        self.assertLess(karte.index('class="knoepfe"'), karte.index("pflichtHinweisHtml("))
        self.assertIn("pauseMachen", karte)
        self.assertNotIn("pflichtHinweisHtml(", block(js, "function heuteLage("))

if __name__ == "__main__":
    unittest.main()
