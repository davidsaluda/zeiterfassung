# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Design Übersicht und Quote“ (Plan 09.12., Welle 3 Runde 1: D1, D2, D3, D16, D23), unabhängig vom Bauteam nur aus dem Auftrag geschrieben.

D1: Hauptkarte Heute mit genau einem Hauptknopf (Kommen bzw. Gehen), Pause und „Beginn korrigieren“ als Textknöpfe; Kennzahl „Woche“ mit
Fortschrittsbalken; Urlaub, Krank, Freizeitkonto als eine Karte. „Kacheln anpassen“ bleibt: gemerkte Wahl alter Geräte gilt weiter, nichts geht verloren.
D2: Quote-Ampel und Ring je Zeitraum als EINE Karte, ein Kachel-Schalter je Zeitraum, alte Wahl umgestellt.
D3: Ring in Ampelfarbe (auch Gelb, --gelb), Grenzmarke außerhalb der Bahn und innerhalb der eigenen Zeichenfläche (ragt nie hinaus in Nachbartext),
Übergang über --dauer-3. D16: Ring wächst mit der Schrift (keine festen Pixel). D23: Kartentitel in einer Stufe (dazu h3.unter).
Grenzfälle: 0 Minuten (Ring leer, Woche 0), Soll 0 (Elternzeit), Teilzeit (Woche voll), über Soll (Balken gedeckelt), Mitternacht (Uhr seit gestern),
Grenze 1 bis 100 %. Keine Routen betroffen (nur Darstellung), darum keine Prüfung von JSON-Kopf und Origin hier.

Annahmen zur Schnittstelle (an den Bau anpassen): Ring weiter über ring(q, text, rot/stufe, grenze) mit Bahn class="bahn" und Marke als <polygon>
in einer eigenen <svg class="m80" viewBox=…>; Kachel-IDs „monat“/„jahr“ oder „quote_monat“/„quote_jahr“ für die Quote-Karte; Textknopf-Klasse eine aus
TEXTKNOPF; Zustände mit Namen nach ZUSTAND_GELB und ZUSTAND_SCHRIFT."""
import json
import math
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402
from test_uebersicht_kacheln import TAG, WOCHE, laeuft, node  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ZUSTAENDE_ORDNER = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")

SPEICHER = "ho_uebersicht"
ALTE_IDS = ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quote_monat", "monat", "quote_jahr", "jahr", "urlaub", "krank", "freizeit"]
QUOTE_MONAT, QUOTE_JAHR = {"quote_monat", "monat"}, {"quote_jahr", "jahr"}
KONTEN = {"urlaub", "krank", "freizeit"}
TEXTKNOPF = re.compile(r'class="[^"]*\b(link|leise|text|textknopf|sek-text)\b')
HAUPTKNOPF = re.compile(r'<button[^>]*class="[^"]*\bprim\b')
ZUSTAND_GELB = re.compile(r"(ring|quote-karte|quote)[a-z0-9-]*gelb|gelb[a-z0-9-]*(ring|quote-karte)")
ZUSTAND_SCHRIFT = re.compile(r"(ring|quote)[a-z0-9-]*(schrift|200)|(schrift|200)[a-z0-9-]*(ring|quote)")
GRENZEN = [1, 10, 25, 50, 75, 80, 90, 99, 100]
QUOTEN = [None, 0, 0.5, 0.8, 1.2]                  # None: noch nichts gearbeitet (0 Minuten); 1,2: über 100 % gedeckelt


# ---- Kacheln anpassen (bereiche.js mit Attrappen)
def kacheln(gemerkt) -> dict:
    """Liest eine gemerkte Wahl (Objekt, Text oder None) mit dem echten uebersichtLesen; alle Module an, mit Grenze, zwei Arbeitsorte.
    Rückgabe {ids, namen, folge, aus}."""
    roh = gemerkt if isinstance(gemerkt, str) or gemerkt is None else json.dumps(gemerkt)
    prog = "\n".join([
        f"const ROH = {json.dumps(roh)};",
        "const speicher = {l: (k, v) => ROH ?? v, s() {}}; const modulAn = () => true, mitGrenze = () => true, einOrt = () => '';",
        lesen("bausteine/bereiche.js"),
        "const s = uebersichtLesen();",
        "console.log(JSON.stringify({ids: UEBERSICHT_KACHELN.map(k => k.id), namen: UEBERSICHT_KACHELN.map(k => k.name), folge: s.folge, aus: s.aus}));"])
    return node_json(prog, letzte_zeile=True)


def sichtbar(stand: dict) -> list:
    """IDs, die die Übersicht zeigt, in der Folge."""
    return [i for i in stand["folge"] if i not in stand["aus"]]


def quote_id(stand: dict, alte: set) -> str:
    """Die eine ID der Quote-Karte eines Zeitraums (eine der alten oder eine neue mit „quote“ und dem Zeitraum im Namen)."""
    wort = "monat" if "monat" in alte else "jahr"
    treffer = [i for i in stand["ids"] if i in alte or ("quote" in i and wort in i)]
    if len(treffer) != 1:
        raise AssertionError(f"je Zeitraum genau eine Quote-Karte erwartet, gefunden {treffer}")
    return treffer[0]


def konten_ids(stand: dict) -> set:
    """IDs der Karte(n) Urlaub/Krank/Freizeitkonto: die alten, soweit es sie noch gibt, und jede neue ID ohne „quote“."""
    neu = {i for i in stand["ids"] if i not in ALTE_IDS and "quote" not in i}
    return (KONTEN & set(stand["ids"])) | neu


@MIT_NODE
class KachelSchalterZusammengelegt(unittest.TestCase):
    """D2: ein Schalter je Zeitraum statt „Quote-Ampel“ und „Quote im“ getrennt."""

    def test_ein_schalter_je_zeitraum(self):
        s = kacheln(None)
        quote_id(s, QUOTE_MONAT)
        quote_id(s, QUOTE_JAHR)

    def test_kein_eigener_ampel_schalter(self):
        self.assertFalse([n for n in kacheln(None)["namen"] if n.startswith("Quote-Ampel")])

    def test_ids_eindeutig(self):
        ids = kacheln(None)["ids"]
        self.assertEqual(len(ids), len(set(ids)))


@MIT_NODE
class AlteWahlBleibtGueltig(unittest.TestCase):
    """D1/D2: gemerkte Wahl alter Geräte wird umgestellt; was sichtbar war, bleibt sichtbar, was ganz aus war, bleibt aus."""

    def pruefe_bekannt(self, s):
        """folge und aus nennen nur bekannte IDs, ohne Doppelte, folge enthält jede ID."""
        self.assertEqual(sorted(s["folge"]), sorted(s["ids"]))
        self.assertTrue(set(s["aus"]) <= set(s["ids"]), s["aus"])
        self.assertEqual(len(s["aus"]), len(set(s["aus"])))

    def test_beide_teile_aus_bleibt_aus(self):
        s = kacheln({"folge": ALTE_IDS, "aus": ["quote_monat", "monat"]})
        self.pruefe_bekannt(s)
        self.assertIn(quote_id(s, QUOTE_MONAT), s["aus"])
        self.assertIn(quote_id(s, QUOTE_JAHR), sichtbar(s))

    def test_nur_ampel_aus_ring_bleibt(self):
        """Ring war sichtbar: die gemeinsame Karte bleibt sichtbar (sonst ginge der Ring verloren)."""
        s = kacheln({"folge": ALTE_IDS, "aus": ["quote_jahr"]})
        self.pruefe_bekannt(s)
        self.assertIn(quote_id(s, QUOTE_JAHR), sichtbar(s))

    def test_nur_ring_aus_ampel_bleibt(self):
        s = kacheln({"folge": ALTE_IDS, "aus": ["monat"]})
        self.pruefe_bekannt(s)
        self.assertIn(quote_id(s, QUOTE_MONAT), sichtbar(s))

    def test_uralte_quote_und_ringe_aus(self):
        """Vor dem 29.11.2026 hieß die Ampel „quote“; mit beiden Ringen aus sind beide Quote-Karten aus."""
        s = kacheln({"folge": ["tag", "woche", "monat", "jahr", "quote"], "aus": ["quote", "monat", "jahr"]})
        self.pruefe_bekannt(s)
        self.assertIn(quote_id(s, QUOTE_MONAT), s["aus"])
        self.assertIn(quote_id(s, QUOTE_JAHR), s["aus"])

    def test_uralte_quote_aus_ringe_an(self):
        s = kacheln({"folge": ["tag", "woche", "monat", "jahr"], "aus": ["quote"]})
        self.assertIn(quote_id(s, QUOTE_MONAT), sichtbar(s))
        self.assertIn(quote_id(s, QUOTE_JAHR), sichtbar(s))

    def test_folge_der_quote_bleibt(self):
        """Das Jahr war ganz nach oben geschoben: die Quote-Karte Jahr steht weiter vor „Heute“."""
        s = kacheln({"folge": ["quote_jahr", "jahr", "tag", "woche", "gleitzeit", "quote_monat", "monat"], "aus": []})
        f = s["folge"]
        self.assertLess(f.index(quote_id(s, QUOTE_JAHR)), f.index("tag"))
        self.assertLess(f.index("tag"), f.index(quote_id(s, QUOTE_MONAT)))

    def test_konten_alle_aus_bleiben_aus(self):
        s = kacheln({"folge": ALTE_IDS, "aus": sorted(KONTEN)})
        self.pruefe_bekannt(s)
        self.assertFalse(konten_ids(s) & set(sichtbar(s)), sichtbar(s))

    def test_konten_eines_aus_rest_bleibt(self):
        """Nur „Krank“ war aus: Urlaub und Freizeitkonto (bzw. die gemeinsame Karte) bleiben sichtbar."""
        s = kacheln({"folge": ALTE_IDS, "aus": ["krank"]})
        self.pruefe_bekannt(s)
        self.assertTrue(konten_ids(s) & set(sichtbar(s)))

    def test_konten_nach_oben_geschoben(self):
        s = kacheln({"folge": ["urlaub", "krank", "freizeit", "tag", "woche", "gleitzeit"], "aus": []})
        erste = next(i for i in s["folge"] if i in konten_ids(s) or i == "tag")
        self.assertIn(erste, konten_ids(s))

    def test_doppelte_und_unbekannte_fallen_weg(self):
        s = kacheln({"folge": ["monat", "quote_monat", "monat", "gibtsnicht", "tag"], "aus": ["gibtsnicht", "quote_monat", "quote_monat"]})
        self.pruefe_bekannt(s)

    def test_unlesbar_ist_standard(self):
        for roh in ("{kaputt", "null", "[]", json.dumps({"folge": "tag", "aus": 5}), ""):
            with self.subTest(roh=roh):
                s = kacheln(roh)
                self.pruefe_bekannt(s)
                self.assertEqual(s["aus"], [])


# ---- Ring (D3, D16)
def ring_html(q, grenze: int, stufe="") -> str:
    """HTML von ring() aus darstellung.js mit Grenze grenze (Modus „mit Grenze“)."""
    prog = "\n".join([
        f"const KONFIG = {{ho_grenze: {int(grenze)}, ho_modus: 'grenze'}}; const mitGrenze = () => true; const esc = s => String(s);",
        block(lesen("darstellung.js"), "function ring("),
        f"console.log(JSON.stringify(ring({json.dumps(q)}, '50,00 %', {json.dumps(stufe)}, {int(grenze)})));"])
    return node_json(prog, letzte_zeile=True)


def css_regeln(text: str) -> list:
    """(Selektor, Inhalt) jeder innersten CSS-Regel; Kommentare entfernt."""
    text = re.sub(r"/\*[\s\S]*?\*/", "", text)
    return [(s.strip(), d) for s, d in re.findall(r"([^{}]+)\{([^{}]*)\}", text)]


def bahn_breite() -> float:
    """Größte Strichbreite der Ring-Bahn in grundlage.css."""
    werte = [float(w) for s, d in css_regeln(lesen("grundlage.css")) if ".ring" in s and ".bahn" in s
             for w in re.findall(r"stroke-width:\s*([\d.]+)", d)]
    if not werte:
        raise AssertionError("keine Strichbreite für .ring .bahn gefunden")
    return max(werte)


@MIT_NODE
class GrenzmarkeAusserhalb(unittest.TestCase):
    """D3: Dreieck der Grenze außerhalb der Bahn und innerhalb seiner Zeichenfläche (ragt nicht in die Zahlen neben dem Ring)."""

    def teile(self, html):
        """Mittelpunkt, Radius, Marke (Punkte) und viewBox der Marke."""
        kreis = re.search(r'<circle class="bahn" cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', html)
        marke = re.search(r'<svg class="m80" viewBox="([-\d. ]+)"[^>]*>\s*<polygon points="([^"]+)"', html)
        self.assertTrue(kreis and marke, html)
        punkte = [tuple(map(float, p.split(","))) for p in marke.group(2).split()]
        return tuple(map(float, kreis.groups())), punkte, list(map(float, marke.group(1).split()))

    def test_ausserhalb_der_bahn(self):
        aussen = bahn_breite() / 2
        for g in GRENZEN:
            for q in QUOTEN:
                with self.subTest(grenze=g, q=q):
                    (cx, cy, r), punkte, _ = self.teile(ring_html(q, g))
                    for x, y in punkte:
                        self.assertGreaterEqual(math.hypot(x - cx, y - cy), r + aussen - 0.05, (x, y))

    def test_in_der_eigenen_flaeche(self):
        for g in GRENZEN:
            with self.subTest(grenze=g):
                _, punkte, (vx, vy, vb, vh) = self.teile(ring_html(0.5, g))
                for x, y in punkte:
                    self.assertTrue(vx <= x <= vx + vb and vy <= y <= vy + vh, f"Marke {x},{y} außerhalb viewBox {vx} {vy} {vb} {vh}")

    def test_null_minuten_ohne_fortschritt(self):
        html = ring_html(None, 80)
        self.assertNotIn('class="fort"', html)
        self.assertIn("Grenze 80", html)                  # Screenreader-Satz bleibt

    def test_ueber_hundert_gedeckelt(self):
        html = ring_html(1.2, 80)
        strich = re.search(r'class="fort"[^>]*stroke-dasharray="([\d.]+) ([\d.]+)"', html)
        self.assertTrue(strich, html)
        self.assertLessEqual(float(strich.group(1)), float(strich.group(2)))


class RingStil(unittest.TestCase):
    """D3 Farbe und Übergang, D16 Größe mit der Schrift."""

    def setUp(self):
        """CSS-Regeln und Token aus grundlage.css."""
        self.regeln = css_regeln(lesen("grundlage.css"))
        self.tokens = dict(re.findall(r"(--[\w-]+):\s*([^;}]+)", lesen("grundlage.css")))

    def test_gelb_in_ampelfarbe(self):
        # Die Farbe kommt von der Ampel der Karte (.hero:has(.quote-ampel.ampel-gelb) .ring .fort) oder einer Klasse am Ring.
        self.assertTrue(any(re.search(r"\.ring\.gelb\b[^,]*\.fort|gelb\b[^,]*\.ring\b[^,]*\.fort", s) and "var(--gelb" in d
                            for s, d in self.regeln), "Ring in Gelb (.fort mit var(--gelb)) fehlt")

    def test_gelb_hell_und_dunkel(self):
        self.assertGreaterEqual(len(re.findall(r"--gelb:\s*#", lesen("grundlage.css"))), 2)

    def test_uebergang_ueber_token(self):
        fort = [d for s, d in self.regeln if re.search(r"\.ring\b[^,]*\.fort\b", s) and "transition" in d]
        self.assertTrue(fort, "kein Übergang am Ring")
        for d in fort:
            self.assertIn("var(--dauer-3)", d)
            self.assertNotRegex(d, r"transition:[^;]*\b\d*\.?\d+m?s\b")

    def wert(self, w: str) -> str:
        """Löst var(--x) über die Festlegung in grundlage.css auf (eine Stufe)."""
        m = re.fullmatch(r"var\((--[\w-]+)\)", w.strip())
        return self.tokens.get(m.group(1), w).strip() if m else w.strip()

    def test_ring_waechst_mit_der_schrift(self):
        """D16: Breite und Höhe des Rings nie als feste Pixel (bei 200 % Schrift bliebe die Zahl sonst im zu kleinen Ring)."""
        fest = [(s, w) for s, d in self.regeln if re.search(r"\.ring(\s+svg)?$", s.split(",")[-1].strip())
                for w in re.findall(r"(?<![-\w])(?:width|height):\s*([^;]+)", d) if re.fullmatch(r"\d+(\.\d+)?px", self.wert(w))]
        self.assertFalse(fest, fest)


class KartentitelZweiStufen(unittest.TestCase):
    """D23: alle Kartentitel der Übersicht in einer Größe, darunter h3.unter als zweite Stufe."""
    TITEL = re.compile(r"\.card\s*>?\s*h2$|\.kachel>span$|\.kachel-kopf$|\.kachel-link$|\)\s*h2$|#einrichtung>h2$")

    def test_eine_groesse(self):
        groessen = set()
        for datei in ("grundlage.css", "seiten/start.css"):
            for s, d in css_regeln(lesen(datei)):
                if "data-design" in s:
                    continue
                for teil in s.split(","):
                    if self.TITEL.search(teil.strip()):
                        groessen.update(re.findall(r"font-size:\s*([^;]+)", d))
        self.assertEqual(len(groessen), 1, groessen)

    def test_unterstufe(self):
        self.assertTrue(any(re.search(r"h3\.unter$", s) and "font-size" in d for s, d in css_regeln(lesen("grundlage.css"))))


# ---- Hauptkarte und Woche (D1)
@MIT_NODE
class Hauptkarte(unittest.TestCase):
    """Ein Hauptknopf (Kommen bzw. Gehen), Pause und „Beginn korrigieren“ als Textknöpfe."""

    def karte(self, st, **kw):
        """HTML von heuteKarte für Stempelstand st (Tag aus test_uebersicht_kacheln)."""
        return node(f"heuteKarte({json.dumps(st)}, {{\"soll_tag\": 480}}, {json.dumps(TAG)}, 'Mittwoch, 18. November', true)",
                    stempel=st if st.get("laeuft") else None, **kw)

    def knopf(self, html, text):
        """Öffnendes Tag des Knopfs mit Beschriftung text."""
        m = re.search(r"(<button[^>]*>)[^<]*" + re.escape(text), html)
        self.assertTrue(m, f"Knopf {text} fehlt")
        return m.group(1)

    def test_laeuft_ein_hauptknopf(self):
        html = self.karte(laeuft())
        self.assertEqual(len(HAUPTKNOPF.findall(html)), 1)
        self.assertIn("Gehen", re.search(r'<button[^>]*class="[^"]*\bprim\b[^>]*>([^<]*)', html).group(1))

    def test_pause_als_textknopf(self):
        self.assertRegex(self.knopf(self.karte(laeuft()), "Pause"), TEXTKNOPF)

    def test_beginn_korrigieren_als_textknopf(self):
        self.assertRegex(self.knopf(self.karte(laeuft()), "Beginn korrigieren"), TEXTKNOPF)

    def test_mitternacht_ein_hauptknopf(self):
        html = self.karte(laeuft(datum="2026-11-17", sekunden=20 * 3600), konfig={"stempel_mitternacht": True})
        self.assertEqual(len(HAUPTKNOPF.findall(html)), 1)
        self.assertRegex(self.knopf(html, "Beginn korrigieren"), TEXTKNOPF)

    def test_null_minuten_ein_hauptknopf(self):
        html = self.karte(laeuft(beginn="12:00", sekunden=0))
        self.assertEqual(len(HAUPTKNOPF.findall(html)), 1)

    def test_aus_kommen_ist_hauptknopf(self):
        html = self.karte({"laeuft": False, "heute": {"ho": "", "dst": ""}})
        self.assertEqual(len(HAUPTKNOPF.findall(html)), 1)
        self.assertIn("Kommen", re.search(r'<button[^>]*class="[^"]*\bprim\b[^>]*>([^<]*)', html).group(1))


def balken(html: str):
    """(Wert, Höchstwert) des Fortschrittsbalkens: <progress>, <meter>, role="progressbar" oder das Bild .k-balken (aria-hidden, die Werte
    stehen als Text daneben; Wert = Breite in % aus data-stil); None ohne Balken."""
    bild = re.search(r'<div class="k-balken"([^>]*)><i data-stil="[^"]*?([\d.]+)%', html)
    if bild:
        assert 'aria-hidden="true"' in bild.group(1), "Balken als Bild ohne aria-hidden"
        return float(bild.group(2)), 100.0
    tag =re.search(r'<(?:progress|meter)\b[^>]*>|<[a-z]+\b[^>]*role="progressbar"[^>]*>', html)
    if not tag:
        return None
    attr = dict(re.findall(r'([\w-]+)="([^"]*)"', tag.group(0)))
    wert, hoechst = attr.get("value", attr.get("aria-valuenow")), attr.get("max", attr.get("aria-valuemax", "100"))
    return float(wert), float(hoechst)


@MIT_NODE
class WocheBalken(unittest.TestCase):
    """Kennzahl „Woche“ mit Fortschrittsbalken (für Screenreader lesbar), gedeckelt und ohne Teilung durch 0."""

    def html(self, ist, soll_text, soll_tag=480):
        """wocheKachel mit Ist ist Minuten und Wochensoll soll_text."""
        h, m = map(int, soll_text.split(":"))  # der Balken liest das Wochensoll aus wochenziel.soll_min (GET /woche)
        wo = {**WOCHE, "ist_min": ist, "soll_woche": soll_text, "tage": [{**TAG, "soll_min": soll_tag}], "wochenziel": {"soll_min": h * 60 + m}}
        return node(f"wocheKachel({json.dumps(wo)}, 47)")

    def wert(self, html):
        """Wert und Höchstwert des Balkens; Fehler ohne Balken."""
        b = balken(html)
        self.assertIsNotNone(b, "kein Fortschrittsbalken (progress, meter oder role=progressbar) in „Diese Woche“")
        return b

    def test_anteil(self):
        v, m = self.wert(self.html(792, "40:00"))
        self.assertAlmostEqual(v / m, 792 / 2400, places=2)

    def test_null_minuten(self):
        v, m = self.wert(self.html(0, "40:00"))
        self.assertEqual(v, 0)
        self.assertGreater(m, 0)

    def test_teilzeit_voll(self):
        v, m = self.wert(self.html(1200, "20:00", soll_tag=240))
        self.assertAlmostEqual(v / m, 1, places=2)

    def test_ueber_soll_gedeckelt(self):
        v, m = self.wert(self.html(3000, "40:00"))
        self.assertLessEqual(v, m)

    def test_dienstbefreiung_voll(self):
        """Woche mit 2:00 Dienstbefreiung: Der Balken folgt dem Wochenziel des Kerns (ist_min mit Auffüllung und Befreiung) wie Saldo und
        Seite Woche, nicht dem gearbeiteten ist_min."""
        wo = {**WOCHE, "ist_min": 2280, "soll_woche": "40:00", "saldo_min": 0, "wochenziel": {"soll_min": 2400, "ist_min": 2400}}
        v, m = self.wert(node(f"wocheKachel({json.dumps(wo)}, 47)"))
        self.assertAlmostEqual(v / m, 1, places=2)

    def test_elternzeit_soll_null(self):
        """Woche ganz in Elternzeit: Soll 0; kein Balken oder ein Balken mit endlichen Werten (nie NaN, Infinity)."""
        html = self.html(0, "00:00", soll_tag=0)
        self.assertNotRegex(html, r"NaN|Infinity")
        b = balken(html)
        if b:
            self.assertTrue(all(math.isfinite(x) for x in b))


@MIT_NODE
class HeuteBalken(unittest.TestCase):
    """Balken der Kachel „Heute“ zählt wie Saldo und Zielsatz mit Auffüllung „Krank im Dienst“ und Dienstbefreiung (ist_soll_min)."""

    def test_arzttermin_voll(self):
        """6:00 gearbeitet und 2:00 Dienstbefreiung bei 8:00 Tagessoll: Balken voll, nicht 75 %."""
        t = {**TAG, "ist_min": 360, "ist_soll_min": 480, "saldo_min": 0}
        b = balken(node(f"heuteKachel({json.dumps(t)}, null)"))
        self.assertIsNotNone(b)
        self.assertAlmostEqual(b[0] / b[1], 1, places=2)

    def test_null_minuten(self):
        t = {**TAG, "ist_min": 0, "ist_soll_min": 0, "saldo_min": -480}
        self.assertEqual(balken(node(f"heuteKachel({json.dumps(t)}, null)"))[0], 0)


# ---- Zustände der Design-Prüfung
class NeueZustaende(unittest.TestCase):
    """Neue Zustände in ZUSTAENDE: Quote-Karte gelb (Ring in Gelb) und große Schrift am Ring."""

    def namen(self):
        """Namen aller Zustände aus werkzeuge/pruefen/zustaende/*.mjs."""
        n = []
        for d in sorted(os.listdir(ZUSTAENDE_ORDNER)):
            if d.endswith(".mjs"):
                with open(os.path.join(ZUSTAENDE_ORDNER, d), encoding="utf-8") as f:
                    n += re.findall(r'\[\s*"([a-z]+/[a-z0-9-]+)"', f.read())
        return n

    def test_gelber_ring(self):
        """Neuer Zustand oder der alte Ampel-Zustand, der jetzt auch den Ring in Gelb prüft (RING_AMPEL)."""
        with open(os.path.join(ZUSTAENDE_ORDNER, "start.mjs"), encoding="utf-8") as f:
            alt = re.search(r'"start/quote-ampel-gelb".{0,400}?RING_AMPEL', f.read(), re.S)
        self.assertTrue([n for n in self.namen() if ZUSTAND_GELB.search(n) and (n != "start/quote-ampel-gelb" or alt)],
                        "Zustand Quote-Karte/Ring gelb fehlt")

    def test_grosse_schrift_ring(self):
        self.assertTrue([n for n in self.namen() if ZUSTAND_SCHRIFT.search(n)], "Zustand Ring/Quote mit großer Schrift fehlt")


if __name__ == "__main__":
    unittest.main()
