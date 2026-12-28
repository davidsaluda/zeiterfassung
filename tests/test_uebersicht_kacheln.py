# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Übersicht nach der Entscheidung des Entwicklers vom 24.11.2026: Karte „Heute“ mit laufender Uhr und Knöpfen, Kachel „Heute“ (Tagessoll, Saldo
heute, Satz des Kerns), „Diese Woche“, „Gleitzeit“ (genau der Gleitzeit-Verlauf der Karte der Seite Woche, letzte 3 Wochen), Urlaub, Freizeit und die Ringe.
Seit 25.11.2026 (Wunsch) ohne Balken in „Heute“ und „Diese Woche“.

Die HTML-Bauer laufen in Node mit den echten Funktionen (start.js, stempeluhr.js, kennzahl.js), erfundenen Antworten und einer Attrappe für
gzKachelBild (Baustein gleitzeit_verlauf.js): die Attrappe schreibt Jahr und Grenzen ins Bild, so prüft der Test, was die Übersicht hineingibt."""
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import _helfer  # noqa: E402
from test_design import alle_stile, bloecke  # noqa: E402
from tests.testhilfen import WANDUHR_OHNE_VERSATZ, node_json  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
# Tag aus GET /woche: Mittwoch mit Soll 8:00, gebucht 5:12, Saldo −2:48
TAG = {"datum": "2026-11-18", "ist_min": 312, "ist_soll_min": 312, "arbeit_min": 480, "soll_min": 480, "saldo_min": -168, "art": ""}
ZIEL = {"satz": "Noch 03:12 bis Tagessoll", "gehen": "", "saldo_heute": "−02:48", "saldo_heute_min": -168, "soll_tag": "08:00", "soll_tag_min": 480, "freizeit": False}
NAECHSTER = {"tag": "Mo 23.11.", "datum": "2026-11-23", "soll": "08:00", "soll_min": 480}   # Feld „naechster“ des Tagesziels (N17 a)
WOCHE = {"von": "2026-11-16", "ist_min": 792, "soll_woche": "40:00", "saldo_min": -148, "tage": [TAG]}
PUNKTE_JAHR = [{"datum": "2026-11-15", "saldo_min": 30}, {"datum": "2026-11-18", "saldo_min": -148}]
ATTRAPPE = ("const gzKachelBild = v => v.punkte.length ? [`<svg data-jahr=\"${v.jahr}\" data-plus=\"${v.plus_min}\" data-minus=\"${v.minus_min}\"></svg>`, "
            "`Verlauf ${v.punkte.length} Punkte`] : ['', ''];")


def _zeilen(js: str, *anfaenge: str) -> list:
    """Einzeilige Festlegungen aus js, die mit einem der anfaenge beginnen."""
    return [z for z in js.splitlines() if z.startswith(anfaenge)]


def node(aufruf: str, konfig: dict = None, stempel: dict = None, lauf_min: int = 0) -> object:
    """Führt aufruf (Ausdruck) mit start.js, stempeluhr.js und kennzahl.js aus; heute ist der 18.11.2026, 12:00. stempel: Stand von GET /stempel
    (None: Uhr aus); lauf_min: Minuten, die laufendeMinuten() liefert (None: echt aus stempel gerechnet). Rückgabe: Ergebnis als JSON."""
    darst, zeitnavi = lesen("darstellung.js"), lesen("bausteine/zeitnavi.js")
    prog = "\n".join([
        "const FEST = new Date(2026, 10, 18, 12, 0).getTime(), D = Date;",
        "Date = class extends D { constructor(...a) { a.length ? super(...a) : super(FEST); } static now() { return FEST; } };",
        f"let KONFIG = {json.dumps({'ho_grenze': 80, 'ho_modus': 'grenze', 'pausen': [[360, 30]], **(konfig or {})})};",
        "const heute = new Date(); const window = globalThis; const speicher = {l: (k, v) => v, s() {}}; let $ = () => null;",
        "const hoModus = () => KONFIG.ho_modus; const mitGrenze = () => hoModus() === 'grenze'; const einOrt = () => ({kein: 'dst', nur: 'ho'})[hoModus()] || '';",
        "const ring = () => '<i class=\"ring\"></i>';",
        _helfer(), *_zeilen(darst, "const iso ", "const saldoKlasse ", "const minuten ", "const pauseAuto ", "const KAPPZEIT_AB ", "const REGELZEIT_VORGABE ", "const TAGESGRENZE_VORGABE ", "const kappRegeln "),
        *_zeilen(lesen("bausteine/tagblatt.js"), "const ZEHN_STUNDEN_MIN ", "function freigabeGrenze("),   # Name der Tagesgrenze (R3, Auftrag 29.11.2026)
        *_zeilen(lesen("grundlage.js"), "const orteText ", "const NOTIZ_MAX "), *_zeilen(lesen("bausteine/gleitzeit_verlauf.js"), "const WOCHE_GLEITZEIT "),
        lesen("bausteine/dauer.js"), lesen("bausteine/kennzahl.js"), lesen("bausteine/pausenleiste.js"),
        block(zeitnavi, "function isoZuDatum("), block(zeitnavi, "function datumZuIso("), block(zeitnavi, "function zeitHeuteIso("),
        ATTRAPPE, WANDUHR_OHNE_VERSATZ, lesen("stempeluhr.js"), lesen("seiten/start.js"),
        f"stempelDaten = {json.dumps(stempel)}; if (stempelDaten) stempelDaten.t0 = Date.now();",
        f"laufendeMinuten = () => {int(lauf_min)};" if stempel and lauf_min is not None else "",
        f"Promise.resolve({aufruf}).then(r => console.log(JSON.stringify(r)));"])
    prog = prog.replace("function laufendeMinuten(", "let laufendeMinuten = function (")   # zum Ersetzen im Test; sonst unverändert
    return node_json(prog)


def laeuft(beginn: str = "07:30", datum: str = "2026-11-18", sekunden: int = 4 * 3600 + 30 * 60) -> dict:
    """Stand von GET /stempel: Uhr läuft im Homeoffice seit beginn am datum."""
    return {"laeuft": True, "art": "ho", "start": f"{datum}T{beginn}:00", "start_text": beginn, "start_datum": datum, "sekunden": sekunden, "heute": {}}


def text(html: str) -> str:
    """Sichtbarer Text ohne Tags (Zeilen durch „|“ getrennt)."""
    return re.sub(r"<[^>]+>", "", html.replace("<br>", "|")).replace("\u00a0", " ")


@MIT_NODE
class KachelHeute(unittest.TestCase):
    """Kachel „Heute“: gearbeitet heute groß, „von 08:00 Tagessoll“, „Saldo heute“ farbig, Satz des Kerns; seit 25.11.2026 ohne Balken."""

    def kachel(self, t=TAG, z=ZIEL, **kw):
        """Liefert das Ergebnis von heuteKachel für Tag und Ziel."""
        return node(f"heuteKachel({json.dumps(t)}, {json.dumps(z)})", **kw)

    def test_arbeitstag_uhr_aus(self):
        html = self.kachel()
        self.assertIn('id="gz-tag" data-min="312">05:12<', html)
        t = text(html)
        self.assertIn("von 08:00 Tagessoll|Saldo heute −02:48|Noch 03:12 bis Tagessoll", t)
        self.assertIn('class="saldo minus"', html)
        self.assertIn('href="#/tag/2026-11-18"', html)                          # Ziel Zeit › Tag heute
        self.assertIn("k-tag", html)
        self.assertNotIn("klein", html)                                         # seit Welle 3 ohne Klasse klein (Reihen in start.css)
        self.assertNotIn("<svg", html)                                         # Wunsch 25.11.2026: keine Balken mehr
        self.assertNotIn('class="mv"', html)

    def test_laufende_uhr_zaehlt_mit(self):
        """Gearbeitet und Saldo laufen mit der Uhr (die Antworten vom Server enthalten sie nicht)."""
        html = self.kachel(z={**ZIEL, "satz": "Bis 16:12 für dein Tagessoll"}, stempel=laeuft(), lauf_min=100)
        self.assertIn(">06:52<", html)                                         # 312 + 100
        self.assertIn("Saldo heute −01:08", text(html))
        self.assertIn("Bis 16:12 für dein Tagessoll", text(html))

    def test_erreicht_plus(self):
        html = self.kachel(t={**TAG, "ist_min": 500, "ist_soll_min": 500, "saldo_min": 20}, z={**ZIEL, "satz": "Tagessoll erreicht (+00:20)"})
        self.assertIn("Saldo heute +00:20", text(html))
        self.assertIn('class="saldo plus"', html)

    def test_null_minuten(self):
        html = self.kachel(t={**TAG, "ist_min": 0, "ist_soll_min": 0, "saldo_min": -480})
        self.assertIn(">00:00<", html)

    def test_wochenende_mit_arbeit(self):
        t = {**TAG, "datum": "2026-11-21", "soll_min": 0, "arbeit_min": 0, "saldo_min": 0, "ist_min": 120, "ist_soll_min": 120, "frei": True}
        html = self.kachel(t=t, z={**ZIEL, "satz": "", "freizeit": True})
        self.assertIn(">02:00<", html)
        self.assertIn("Kein Arbeitstag · zählt zum Freizeitkonto", text(html))
        self.assertNotIn("Saldo heute", html)
        self.assertNotIn("Tagessoll", html)

    def test_feiertag_ohne_freizeitmodul(self):
        t = {**TAG, "soll_min": 0, "arbeit_min": 0, "saldo_min": 0, "ist_min": 60, "frei": True}
        html = self.kachel(t=t, z={**ZIEL, "satz": "", "freizeit": True}, konfig={"module_aus": ["freizeit"]})
        self.assertNotIn("Saldo heute", html)
        self.assertIn("Kein Arbeitstag", text(html))
        self.assertNotIn("Freizeitkonto", html)

    def test_abwesenheit_art_gross(self):
        html = self.kachel(t={**TAG, "art": "urlaub", "ist_min": 0}, z={**ZIEL, "satz": ""})
        # Debugging 30.11.2026 (kachel-schrift): weiches Trennzeichen, bei großer Schrift „Erholungs-|urlaub“ statt hartem Bruch
        self.assertIn(">Erholungs­urlaub<", html)
        self.assertIn(">Freizeit­ausgleich<", self.kachel(t={**TAG, "art": "freizeit", "ist_min": 0}, z={**ZIEL, "satz": ""}))
        # Prüfbefund 24.11.2026: die Art passt sich nach ihrem längsten Stück der Kachel an, nie „Gleitta|g“; Sichtung 13.12.2026: gezählt wird an der
        # Fuge samt Trennstrich („Erholungs-“ 10), sonst stand „Erholungsurlaub“ deutlich kleiner als „Frei“
        self.assertIn('data-stil="--zeichen:10"', html)
        for art, stueck in (("angespart", 7), ("familientag", 9), ("dienstbefreiung_tag", 9)):   # „sparter“, „Familien-“, „befreiung“
            self.assertIn(f'data-stil="--zeichen:{stueck}"', self.kachel(t={**TAG, "art": art, "ist_min": 0}, z={**ZIEL, "satz": ""}))
        self.assertIn('data-stil="--zeichen:8"', self.kachel(t={**TAG, "art": "gleittag", "ist_min": 0}, z={**ZIEL, "satz": ""}))
        self.assertIn('data-stil="--zeichen:6"', self.kachel(t={**TAG, "art": "krank_attest", "ist_min": 0}, z={**ZIEL, "satz": ""}))   # „Krank mit Attest“: längstes Wort „Attest“
        self.assertNotIn("gz-tag", html)
        self.assertNotIn("Saldo heute", html)

    def test_gleittag_art_gross(self):
        html = self.kachel(t={**TAG, "art": "gleittag", "arbeit_min": 0, "ist_min": 0, "saldo_min": -480}, z={**ZIEL, "satz": ""})
        self.assertIn(">Gleittag<", html)

    def test_krank_im_dienst_zaehlt_als_arbeitstag(self):
        html = self.kachel(t={**TAG, "art": "krank_dienst", "ist_soll_min": 480, "saldo_min": 0})
        self.assertIn('id="gz-tag"', html)
        self.assertIn("Saldo heute 00:00", text(html))

    def test_freier_wochentag_mit_arbeit_zaehlt_zur_gleitzeit(self):
        """Prüfbefund 24.11.2026: Tag ohne Soll, der kein freier Tag ist (Teilzeit, Elternzeit-Abschnitt mit 0 Stunden): Die Arbeit geht in die
        Gleitzeit (woche.saldo_tag), nicht ins Freizeitkonto. Kein Satz zum Freizeitkonto, dafür der Saldo heute."""
        t = {**TAG, "soll_min": 0, "arbeit_min": 0, "ist_min": 120, "ist_soll_min": 120, "saldo_min": 120, "frei": False, "vor_beginn": False}
        html = self.kachel(t=t, z={**ZIEL, "satz": "", "freizeit": False})
        self.assertIn("Kein Arbeitstag", text(html))
        self.assertNotIn("Freizeitkonto", html)
        self.assertIn("Saldo heute +02:00", text(html))

    def test_leerer_freier_tag_ohne_saldo(self):
        """Wochenende ohne Arbeit und Tag vor „ab“: weder Freizeit-Satz noch Saldo."""
        for t in ({**TAG, "datum": "2026-11-21", "soll_min": 0, "arbeit_min": 0, "ist_min": 0, "ist_soll_min": 0, "saldo_min": 0, "frei": True},
                  {**TAG, "soll_min": 0, "arbeit_min": 0, "ist_min": 60, "ist_soll_min": 60, "saldo_min": 0, "frei": False, "vor_beginn": True}):
            with self.subTest(t=t):
                html = self.kachel(t=t, z={**ZIEL, "satz": "", "freizeit": False})
                self.assertEqual(text(html).count("Kein Arbeitstag"), 1)
                self.assertNotIn("Freizeitkonto", html)
                self.assertNotIn("Saldo heute", html)

    def test_frei_mit_naechstem_arbeitstag(self):
        """N17 a: freier Tag ohne Arbeit und ohne Uhr: „Frei“ groß statt „00:00“, darunter der nächste Arbeitstag mit Tagessoll vom Server."""
        t = {**TAG, "datum": "2026-11-21", "soll_min": 0, "arbeit_min": 0, "ist_min": 0, "ist_soll_min": 0, "saldo_min": 0, "frei": True}
        html = self.kachel(t=t, z={**ZIEL, "satz": "", "naechster": NAECHSTER})
        self.assertIn(">Frei<", html)
        self.assertNotIn("gz-tag", html)
        self.assertEqual(text(html).split("Frei", 1)[1], "Nächster Arbeitstag|Mo 23.11. · Soll 08:00")

    def test_feiertag_mit_namen(self):
        t = {**TAG, "soll_min": 0, "arbeit_min": 0, "ist_min": 0, "ist_soll_min": 0, "saldo_min": 0, "frei": True, "feiertag": "Buß- und Bettag"}
        self.assertIn("Buß- und Bettag|Nächster Arbeitstag|Mo 23.11. · Soll 08:00", text(self.kachel(t=t, z={**ZIEL, "satz": "", "naechster": NAECHSTER})))

    def test_frei_ohne_naechsten(self):
        """Elternzeit ohne Stunden: kein nächster Arbeitstag, dann wie bisher „Kein Arbeitstag“."""
        t = {**TAG, "soll_min": 0, "arbeit_min": 0, "ist_min": 0, "ist_soll_min": 0, "saldo_min": 0, "frei": False}
        html = self.kachel(t=t, z={**ZIEL, "satz": "", "naechster": None})
        self.assertIn(">Frei<", html)
        self.assertIn("Kein Arbeitstag", text(html))

    def test_frei_mit_laufender_uhr_bleibt_die_zeit(self):
        t = {**TAG, "soll_min": 0, "arbeit_min": 0, "ist_min": 0, "ist_soll_min": 0, "saldo_min": 0, "frei": True}
        html = self.kachel(t=t, z={**ZIEL, "satz": "", "freizeit": True, "naechster": NAECHSTER}, stempel=laeuft(), lauf_min=30)
        self.assertIn('id="gz-tag" data-min="0">00:30<', html)
        self.assertNotIn(">Frei<", html)
        self.assertIn("Kein Arbeitstag · zählt zum Freizeitkonto", text(html))

    def test_abwesend_bis_und_naechster(self):
        html = self.kachel(t={**TAG, "art": "urlaub", "ist_min": 0, "arbeit_min": 0}, z={**ZIEL, "satz": "", "abwesend_bis": "Fr 20.11.", "naechster": NAECHSTER})
        self.assertIn(">Erholungs­urlaub<", html)
        self.assertIn("bis Fr 20.11.|Nächster Arbeitstag|Mo 23.11. · Soll 08:00", text(html))

    def test_ohne_gleitzeit_kein_saldo(self):
        html = self.kachel(konfig={"module_aus": ["gleitzeit"]})
        self.assertNotIn("Saldo", html)
        self.assertIn("von 08:00 Tagessoll", text(html))

    def test_uhr_seit_gestern_zaehlt_nicht_heute(self):
        """Mitternacht: läuft die Uhr seit gestern, gehört ihre Zeit zum Vortag (laufendeMinuten ist dann 0)."""
        html = node(f"heuteKachel({json.dumps(TAG)}, {json.dumps(ZIEL)})", stempel=laeuft(datum="2026-11-17", sekunden=20 * 3600))
        self.assertIn(">05:12<", html)


@MIT_NODE
class KachelWoche(unittest.TestCase):
    """„Diese Woche“: Ist der KW groß (live), „von 40:00 in KW 47“, „Saldo bis heute“; seit 25.11.2026 ohne Balken."""

    def kachel(self, **kw):
        """Liefert das Ergebnis von wocheKachel für die Testwoche."""
        return node(f"wocheKachel({json.dumps(WOCHE)}, 47)", **kw)

    def test_werte(self):
        html = self.kachel()
        self.assertIn('id="gz-kw" data-min="792">13:12<', html)
        self.assertIn("von 40:00 in KW 47|Saldo bis heute −02:28", text(html))
        self.assertIn('href="#/woche"', html)
        self.assertNotIn("<svg", html)

    def test_laufende_woche_live(self):
        html = self.kachel(stempel=laeuft(), lauf_min=60)
        self.assertIn(">14:12<", html)
        self.assertIn("Saldo bis heute −01:28", text(html))

    def test_ohne_gleitzeit(self):
        html = self.kachel(konfig={"module_aus": ["gleitzeit"]})
        self.assertNotIn("Saldo", html)


@MIT_NODE
class KachelGleitzeit(unittest.TestCase):
    """„Gleitzeit“: Konto groß, „Stand heute“, Kappung, Gleitzeit-Verlauf wie die Karte der Seite Woche (Wunsch 25.11.2026)."""

    def test_werte_und_linie(self):
        gz = {"konto": "+12:30", "konto_min": 750, "kappung": {"text": "gekappt am 30.09.: 07:30 Std. verfallen"}}
        gv = {"jahr": 2026, "plus_min": 2400, "minus_min": 1200, "punkte": PUNKTE_JAHR}
        html = node(f"gleitzeitKachel({json.dumps(gz)}, {json.dumps(gv)})")
        self.assertIn("Stand heute|gekappt am 30.09.: 07:30 Std. verfallen", text(html))
        self.assertNotIn("Saldo bis heute", html)
        self.assertIn('<div class="mv" id="gz-kachel"><svg data-jahr="2026" data-plus="2400" data-minus="1200">', html)
        self.assertIn('<span class="sr" id="gz-kachel-satz">Verlauf 2 Punkte</span>', html)
        self.assertIn('href="#/woche/gleitzeit"', html)

    def test_ohne_verlauf(self):
        html = node(f"gleitzeitKachel({json.dumps({'konto': '00:00', 'konto_min': 0, 'kappung': None})}, null)")
        self.assertNotIn("<svg", html)


@MIT_NODE
class QuoteZeilen(unittest.TestCase):
    """N17 c (Entscheidung des Entwicklers 13.12.2026): Zahlen der Quote-Karten in kurzen Zeilen statt einer langen Zeile mit Trennern:
    HO und Büro, darunter was noch möglich ist; im Jahr die Prognose, darunter Reserve und Luft."""
    MO = {"text": {"ho": "62:19", "dst": "09:21"}}
    HO = {"monat_block": {"rest": "00:00", "rest_tage": 0, "rest_tage_std": "00:00"}}

    def zeilen(self, aufruf, **kw):
        """Sichtbarer Text der Zeilen (Zeilen durch „|“ getrennt)."""
        return text(node(f"quoteZeilen({aufruf})", **kw))

    def test_monat(self):
        ho = {"monat_block": {"rest": "77:47", "rest_tage": 9, "rest_tage_std": "05:47"}}
        self.assertEqual(self.zeilen(f"quoteZahlenMonat({json.dumps(self.MO)}, {json.dumps(ho)})"), "62:19 HO · 09:21 Büro|noch 77:47 HO möglich (9 Tage und 05:47)")

    def test_monat_ohne_grenze(self):
        self.assertEqual(self.zeilen(f"quoteZahlenMonat({json.dumps(self.MO)}, {json.dumps(self.HO)})", konfig={"ho_modus": "ohne"}), "62:19 HO · 09:21 Büro")

    def test_jahr_mit_prognose(self):
        ja = {"text": {"ho": "1:00", "dst": "2:00"}, "jahr_prognose": {"status": "ok", "quote_ende": "50,07 %", "reserve": "561:02", "reserve_tage": 70, "grenze": 80}}
        self.assertEqual(self.zeilen(f"quoteZahlenJahr({json.dumps(ja)})"), "Prognose Jahresende 50,07 %|561:02 Std. (70 Tage) · Luft bis 80 %")

    def test_jahr_ueber(self):
        ja = {"text": {"ho": "1:00", "dst": "2:00"}, "jahr_prognose": {"status": "ueber", "quote_ende": "85,00 %", "reserve": "12:00", "reserve_tage": 2, "grenze": 80}}
        self.assertEqual(self.zeilen(f"quoteZahlenJahr({json.dumps(ja)})"), "Prognose Jahresende 85,00 %|12:00 Std. zu viel HO")


@MIT_NODE
class KachelnText(unittest.TestCase):
    """Urlaub „26 Tage“ / „von 39 übrig“ / „Gleittage 16 von 20“, Freizeitkonto mit neuem Text, Ring ohne Satz zum Pfeil."""

    def test_urlaub(self):
        u = {"rest": 26, "anspruch": 30, "uebertrag": 9, "gleittage_rest": 16, "gleittage_max": 20, "familientage_aktiv": True, "familientage_rest": 1, "familientage_max": 2}
        html = node(f"urlaubKachel({json.dumps(u)})")
        self.assertIn(">26 Tage<", html.replace("\u00a0", " "))
        self.assertIn("von 39 übrig|Gleittage 16 von 20|Familientage 1 von 2", text(html))
        self.assertNotIn("Gleittage", node(f"urlaubKachel({json.dumps(u)})", konfig={"module_aus": ["gleittage"]}))

    def test_freizeit_und_ring_quelltext(self):
        start = lesen("seiten/start.js")
        self.assertIn('"Arbeit an Wochenende und Feiertag"', start)
        self.assertNotIn("Pfeil am Ring", start)
        self.assertNotIn("Wochenend- und Feiertagsarbeit", start)


@MIT_NODE
class HeuteKarte(unittest.TestCase):
    """Karte „Heute“ oben: Datum, bei laufender Uhr Ort und Beginn, „Läuft seit … Std.“ (tickt), Knöpfe „Gehen (12:00)“ (Uhrzeit von jetzt, Auftrag 29.11.2026), „Beginn korrigieren“,
    „Heute eintragen“; kein Satz zum Wochensoll. Ein Tag mit Art nennt die Art statt „Noch nichts eingetragen“."""

    def karte(self, st, t=TAG, he=None, art_in_kachel=False, **kw):
        """Liefert das Ergebnis von heuteKarte für Stempelstand, Tag und Heute-Werte."""
        return node(f"heuteKarte({json.dumps(st)}, {json.dumps(he or {'soll_tag': 480})}, {json.dumps(t)}, 'Mittwoch, 18. November', {json.dumps(art_in_kachel)})",
                    stempel=st if st.get("laeuft") else None, **kw)

    def test_laufende_uhr(self):
        html = self.karte(laeuft())
        t = text(html)
        self.assertIn("Mittwoch, 18. November", t)
        self.assertIn("Homeoffice seit 07:30 Uhr", t)
        self.assertIn('Läuft seit <span id="hk-lauf">04:30</span> Std.', html.replace("\u00a0", " "))
        for knopf in ("Gehen (12:00)", "Beginn korrigieren", "Heute eintragen"):
            self.assertIn(">" + knopf + "<", html)
        self.assertIn('data-klick="beginnKorrigieren"', html)
        self.assertNotIn("Wochensoll", html)

    def test_seit_gestern_ohne_mitternacht_keine_korrektur(self):
        html = self.karte(laeuft(datum="2026-11-17", sekunden=20 * 3600))
        self.assertNotIn("Beginn korrigieren", html)
        self.assertIn("Gehen (12:00)", html)

    def test_seit_gestern_mit_mitternacht_korrektur(self):
        html = self.karte(laeuft(datum="2026-11-17", sekunden=20 * 3600), konfig={"stempel_mitternacht": True})
        self.assertIn("Beginn korrigieren", html)

    def test_tag_mit_art(self):
        html = self.karte({"laeuft": False, "heute": {"ho": "", "dst": ""}}, t={**TAG, "art": "urlaub"})
        self.assertIn(">Erholungs­urlaub<", html)
        self.assertNotIn("Noch nichts eingetragen", html)
        self.assertIn(">Kommen<", html)

    def test_art_nur_einmal_mit_kachel(self):
        """Befund 150: Zeigt die Kachel „Heute“ die Art schon groß, nennt die Karte sie nicht noch einmal (sonst stand „Gleittag“ doppelt)."""
        html = self.karte({"laeuft": False, "heute": {"ho": "", "dst": ""}}, t={**TAG, "art": "gleittag"}, art_in_kachel=True)
        self.assertNotIn("Gleittag", html)
        self.assertIn("Heute abwesend", text(html))
        self.assertNotIn("Noch nichts eingetragen", html)

    def test_uebersicht_reicht_kachel_durch(self):
        """Die Übersicht sagt der Karte, ob die Kachel „Heute“ sichtbar ist (ausgeblendet: Karte nennt die Art)."""
        js = lesen("seiten/start.js")
        self.assertIn('heuteKarte(st, he, tagHeute, langes, stand.folge.includes("tag") && !stand.aus.includes("tag"), !wahl)', js)

    def test_noch_nichts(self):
        self.assertIn("Noch nichts eingetragen", self.karte({"laeuft": False, "heute": {"ho": "", "dst": ""}}))

    def test_frei(self):
        self.assertIn("Heute ist frei", self.karte({"laeuft": False, "heute": {"ho": "", "dst": ""}}, he={"soll_tag": 0}, t={**TAG, "soll_min": 0}))


class OhneBalken(unittest.TestCase):
    """Wunsch 25.11.2026: Die Übersicht holt keine Saldo-Punkte mehr für Balken; für die Kachel Gleitzeit den Verlauf der Seite Woche (letzte 3 Wochen,
    ohne Modul keine Anfrage: gleitzeitVerlauf)."""

    def test_abruf(self):
        start = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertNotIn("/gleitzeit/saldo", lesen("seiten/start.js"))
        self.assertIn('gleitzeitVerlauf("woche", zeitHeuteIso(), true)', start)                 # genau der Verlauf der Seite Woche (Wunsch 25.11.2026)
        self.assertIn("gzVerlaufEinpassen()", start)


@MIT_NODE
class Live(unittest.TestCase):
    """uebersichtLaufend schreibt Saldo und „Läuft seit“ nur, wenn sich der Text ändert (kein Flackern, Screenreader in Ruhe)."""

    def test_schreibt_nur_bei_aenderung(self):
        prog = ("(() => { const el = {}, schreib = [];"
                " for (const id of ['gz-saldo-tag', 'hk-lauf']) el[id] = {dataset: {min: '-168'}, className: '',"
                "  set innerHTML(h) { schreib.push(id); this._h = h; }, set textContent(t) { schreib.push(id); this._t = t; }};"
                " $ = s => el[s.slice(1)] || null;"
                " uebersichtLaufend(); uebersichtLaufend(); return [schreib, el['gz-saldo-tag']._t, el['hk-lauf']._t]; })()")
        schreib, saldo, lauf = node(prog, stempel=laeuft(), lauf_min=5)
        self.assertEqual(schreib, ["gz-saldo-tag", "hk-lauf"])          # zweiter Takt ohne Änderung: nichts geschrieben
        self.assertEqual(saldo, "−02:43")
        self.assertEqual(lauf, "04:30")

    def ziel_live(self, saldo_min, lauf_min, gehen="16:12"):
        """Satz der Kachel „Heute“ nach zwei Takten von uebersichtLaufend: [Text, Zahl der Schreibzugriffe]."""
        t = {**TAG, "saldo_min": saldo_min}
        prog = (f"(() => {{ const html = heuteKachel({json.dumps(t)}, {json.dumps({**ZIEL, 'satz': f'Bis {gehen} für dein Tagessoll', 'gehen': gehen})});"
                r" const m = html.match(/id=\"gz-ziel-tag\" data-min=\"(-?\d+)\">([^<]*)</); if (!m) return null;"
                " const e = {dataset: {min: m[1]}, n: 0, _t: m[2], set textContent(t) { this.n++; this._t = t; }};"
                " $ = s => s === '#gz-ziel-tag' ? e : null; uebersichtLaufend(); uebersichtLaufend(); return [e._t, e.n]; })()")
        return node(prog, stempel=laeuft(), lauf_min=lauf_min)

    def test_satz_wechselt_bei_erreichtem_soll(self):
        """Prüfbefund 24.11.2026: Ist das Tagessoll bei laufender Uhr erreicht, wechselt „Bis 16:12 …“ ohne neues Zeichnen auf „Tagessoll erreicht (+00:20)“,
        derselbe Wert wie „Saldo heute“ daneben."""
        self.assertEqual(self.ziel_live(-168, 188), ["Tagessoll erreicht (+00:20)", 1])
        self.assertEqual(self.ziel_live(-168, 168), ["Tagessoll erreicht (+00:00)", 1])     # 0 Minuten: wie fmt_saldo mit „+“
        self.assertEqual(self.ziel_live(-168, 100), ["Bis 16:12 für dein Tagessoll", 0])   # noch offen: Satz des Kerns bleibt

    def test_satz_erreicht_wie_im_kern(self):
        sys.path.insert(0, os.path.join(HIER, "..", "app"))
        from kern import woche
        self.assertIn(f'ZIEL_ERREICHT_JS = "{woche.ZIEL_ERREICHT.replace("{plus}", "")}"', lesen("stempeluhr.js"))

    def test_minute_wie_gehen(self):
        """Kommen 18:29:40, jetzt 18:33:10: Der Dienst liefert den Beginn ohne Sekunden (18:29:00, sekunden 250, StatusOhneSekunden), „Gehen“ bucht
        Minute 33 minus Minute 29 = 4 (K4); die Oberfläche zählt dieselbe Minute, um 18:32:59 noch 3."""
        uhr = {**laeuft("18:29"), "sekunden": 250, "live": [[0, 0, 1]]}
        self.assertEqual(node("[laufendeMinuten(), stempelMinuten()]", stempel=uhr, lauf_min=None), [4, 4])
        self.assertEqual(node("stempelMinuten()", stempel={**uhr, "sekunden": 239}, lauf_min=None), 3)

    def test_noch_bis_tagessoll_zaehlt_mit_saldo(self):
        """Fund 15.12.2026 (Live-Stand: „Saldo heute −07:57“, aber „Noch 07:58 bis Tagessoll“): Ist das Soll heute nicht mehr erreichbar (kein
        gehen), blieb der Satz auf dem Stand des Abrufs, der Saldo zählte weiter. Beide rechnen aus derselben Minute und ergeben zusammen 0 (Kommen 18:29:40, jetzt 18:33:10)."""
        t, z = {**TAG, "ist_min": 0, "ist_soll_min": 0, "saldo_min": -480}, {**ZIEL, "satz": "Noch 07:58 bis Tagessoll", "gehen": ""}
        uhr = {**laeuft("18:29"), "sekunden": 250, "live": [[0, 0, 1]]}
        prog = (f"(() => {{ const html = heuteKachel({json.dumps(t)}, {json.dumps(z)}), el = {{}};"
                r" for (const m of html.matchAll(/<span( data-noch)? id=\"(gz-[a-z-]+)\"[^>]*data-min=\"(-?\d+)\"[^>]*>([^<]*)</g))"
                " el[m[2]] = {dataset: {min: m[3], ...(m[1] ? {noch: ''} : {})}, _t: m[4], set textContent(x) { this._t = x; }};"
                " $ = s => el[s.slice(1)] || null; uebersichtLaufend(); return [el['gz-saldo-tag']._t, el['gz-ziel-tag']?._t]; })()")
        saldo, satz = node(prog, stempel=uhr, lauf_min=None)
        self.assertEqual([saldo, satz], ["−07:56", "Noch 07:56 bis Tagessoll"])
        erreicht = node(prog.replace('"saldo_min": -480', '"saldo_min": -3'), stempel=uhr, lauf_min=None)
        self.assertEqual(erreicht, ["+00:01", "Tagessoll erreicht (+00:01)"])

    def test_satz_noch_wie_im_kern(self):
        sys.path.insert(0, os.path.join(HIER, "..", "app"))
        from kern import woche
        self.assertIn(f'ZIEL_NOCH_JS = "{woche.ZIEL_NOCH.replace("{fehlt}", "()")}"', lesen("stempeluhr.js"))

    def test_angebunden_ohne_aria_live(self):
        self.assertNotIn("aria-live", block(lesen("stempeluhr.js"), "function uebersichtLaufend("))
        self.assertIn("uebersichtLaufend();", block(lesen("stempeluhr.js"), "function gleitzeitLaufend("))


@MIT_NODE
class BeginnKorrigieren(unittest.TestCase):
    """Beginn der laufenden Uhr korrigieren (POST /api/stempel, aktion „beginn“): nur, wenn die Uhr heute begann, mit der Regel
    „Stempeluhr über Mitternacht“ auch seit einem früheren Tag. Blatt nur mit der Uhrzeit (vorbelegt), Fehler im Blatt, Eingabe bleibt, Rückgängig."""

    def test_erlaubt(self):
        self.assertTrue(node("beginnKorrigierbar()", stempel=laeuft()))
        self.assertFalse(node("beginnKorrigierbar()", stempel=laeuft(datum="2026-11-17", sekunden=20 * 3600)))
        self.assertTrue(node("beginnKorrigierbar()", stempel=laeuft(datum="2026-11-17", sekunden=20 * 3600), konfig={"stempel_mitternacht": True}))
        self.assertTrue(node("beginnKorrigierbar()", stempel=laeuft(datum="2026-11-19", sekunden=0)))      # Beginn an einem künftigen Tag (Gerät mit falschem Datum)
        self.assertFalse(node("beginnKorrigierbar()"))

    def test_blatt_und_senden(self):
        uhr = lesen("stempeluhr.js")
        blatt = block(uhr, "function beginnKorrigieren(")
        self.assertIn('value="${esc(stempelDaten.start_text)}"', blatt)
        self.assertIn('id="s-fehler"', blatt)
        senden = block(uhr, "async function beginnSenden(")
        self.assertIn('{aktion: "beginn", beginn}', senden)
        self.assertIn('formFehler($("#s-fehler"), e.message', senden)             # Blatt bleibt offen, die Eingabe auch
        self.assertLess(senden.index("stempelUebernehmen(r, false)"), senden.index("rueckgaengigZeigen(r, "))

    def test_erreichbar_aus_blatt_und_band(self):
        uhr = lesen("stempeluhr.js")
        self.assertIn("beginnKorrigieren", block(uhr, "async function stempelBlatt("))
        band = block(uhr, "function stempelAnzeige(")
        self.assertIn("beginnKorrigieren", band)
        self.assertNotIn('setAttribute("role", "button")', band)                  # zwei echte Knöpfe statt eines Bands als Knopf


@MIT_NODE
class Gehen(unittest.TestCase):
    """Gehen: Meldung „Gehen um 16:05 Uhr gebucht · 08:05 Std.“ (Ende vor dem Warten auf den Dienst gemerkt), Taste „Gehen (12:00)“,
    ohne Regel „über Mitternacht“ liegt das Ende immer am Starttag."""

    def test_meldung(self):
        self.assertEqual(node("gehenText({ende: '2026-11-18T16:05:00', gebucht: '08:05', pause_min: 0})"), "Gehen um 16:05 Uhr gebucht · 08:05 Std.")
        self.assertEqual(node("gehenText({ende: '2026-11-18T16:35:00', gebucht: '08:35', pause_min: 30})"), "Gehen um 16:35 Uhr gebucht · 08:35 Std. (Pause 00:30).")

    def test_meldung_ohne_ende_nennt_jetzt(self):
        """Prüfbefund 24.11.2026: Feld Ende geleert, der Dienst bucht bis jetzt; die Meldung nennt die Uhrzeit statt „bis  Uhr“. Seit Debugging 29.11.
        (oberflaeche2) kommt die Uhrzeit aus dem gebuchten Ende der Antwort (r.ende), auch bei leerem Feld."""
        s = block(lesen("stempeluhr.js"), "async function gehenSenden(")
        self.assertIn("gehenText(r)", s)
        self.assertEqual(node("gehenText({ende: '2026-11-18T09:41:00', gebucht: '01:41', pause_min: 0})"), "Gehen um 09:41 Uhr gebucht · 01:41 Std.")

    def test_ende_von_hand_seit_vortag(self):
        """Prüfbefund 24.11.2026: Ohne Regel „über Mitternacht“ und mit einer Uhr seit gestern muss das Ende von Hand am Starttag liegen
        (stempel.stop: ENDE_AM_STARTTAG), auch wenn sie noch keine 10 Stunden läuft. Mit der Regel erst ab 10 Stunden."""
        kurz, lang = laeuft(beginn="22:00", datum="2026-11-17", sekunden=3 * 3600), laeuft(beginn="22:00", datum="2026-11-17", sekunden=14 * 3600)
        self.assertTrue(node("gehenNachtragen()", stempel=kurz))
        self.assertFalse(node("gehenNachtragen()", stempel=kurz, konfig={"stempel_mitternacht": True}))
        self.assertTrue(node("gehenNachtragen()", stempel=lang, konfig={"stempel_mitternacht": True}))
        self.assertFalse(node("gehenNachtragen()", stempel=laeuft(sekunden=11 * 3600)))       # seit heute: kein Nachtragen
        self.assertIn("const vergessen = gehenNachtragen();", block(lesen("stempeluhr.js"), "async function stempelBlatt("))

    def test_beginn_an_kuenftigem_tag(self):
        """Uhr von einem Gerät mit falschem Datum: Die Frage „Gehen vergessen?“ kommt nicht, das Blatt verweist auf den Beginn. Das Ende bleibt leer und
        „Pause“ fehlt wie bei einem früheren Tag, auch mit „über Mitternacht“ (jetzt läge vor dem Beginn)."""
        kuenftig, frueher = laeuft(datum="2026-11-19", sekunden=0), laeuft(datum="2026-11-17", sekunden=3600)
        for regel in (False, True):
            with self.subTest(mitternacht=regel):
                self.assertEqual(node("[gehenVergessen(), gehenNachtragen(), nachtragenHinweisHtml()]", stempel=kuenftig,
                                      konfig={"stempel_mitternacht": regel}),
                                 [False, True, '<p class="hinweis" role="status">Der Beginn liegt am 19.11.2026, also in der Zukunft. Bitte den Beginn korrigieren.</p>'])
        self.assertTrue(node("gehenVergessen()", stempel=frueher))
        self.assertIn("vergessen?</b> Die Zeit läuft seit dem 17.11.2026.", node("nachtragenHinweisHtml()", stempel=frueher))
        self.assertEqual(node("nachtragenHinweisHtml()", stempel=laeuft()), "")
        self.assertIn("${nachtragenHinweisHtml()}", block(lesen("stempeluhr.js"), "async function stempelBlatt("))

    def test_beginn_vor_dem_uebernehmen(self):
        """Die Meldung braucht nichts aus stempelDaten (nach stempelUebernehmen läuft keine Uhr mehr): sie kommt nur aus der Antwort."""
        uhr = lesen("stempeluhr.js")
        for name in ("async function schnellGehen(", "async function gehenSenden("):
            with self.subTest(name):
                r = block(uhr, name)
                self.assertLess(r.index("stempelUebernehmen(r, true)"), r.index("gehenText(r)"))
        self.assertNotIn("stempelDaten", block(uhr, "const gehenText =").splitlines()[0])

    def test_name_der_taste(self):
        self.assertEqual(node("stempelKnopf(stempelDaten)", stempel=laeuft()), "Gehen (12:00)")
        self.assertEqual(node("stempelKnopf({laeuft: false})"), "Kommen")
        self.assertIn("stempelTasteName()", block(lesen("stempeluhr.js"), "function stempelAnzeige("))
        self.assertIn("gehenSofortName()", [z for z in lesen("stempeluhr.js").splitlines() if z.startswith("const stempelTasteName ")][0])

    def test_ende_am_starttag_ohne_mitternacht(self):
        st = laeuft(beginn="22:00", datum="2026-11-17", sekunden=14 * 3600)
        self.assertEqual(node("gehenAm('06:00')", stempel=st), "17.11.2026")
        self.assertEqual(node("gehenAm('06:00')", stempel=st, konfig={"stempel_mitternacht": True}), "18.11.2026")


@MIT_NODE
class VerlaufUnten(unittest.TestCase):
    """Gestreckte Kachel (neben der höheren Heute-Karte, große Schrift): Der Verlauf ist ein eigenes Kind der Kachel hinter dem Zusatz und rückt
    an den unteren Rand; so stehen die Verläufe zweier Kacheln einer Reihe auf gleicher Höhe und der Leerraum liegt zwischen Text und Bild."""

    def pruefen(self, html):
        """Verlauf (div.mv) steht hinter </small>, der Satz für den Screenreader bleibt im Zusatz (aria-describedby)."""
        zusatz, rest = html.split("</small>", 1)
        self.assertIn('<div class="mv"', rest)
        self.assertNotIn('class="mv"', zusatz)
        self.assertIn('class="sr"', zusatz)

    def test_gleitzeit(self):
        """Seit 25.11.2026 hat nur noch die Kachel „Gleitzeit“ einen Verlauf."""
        gv = {"jahr": 2026, "plus_min": 2400, "minus_min": 1200, "punkte": PUNKTE_JAHR}
        self.pruefen(node(f"gleitzeitKachel({json.dumps({'konto': '+12:30', 'konto_min': 750, 'kappung': None})}, {json.dumps(gv)})"))

    def test_css_unten_mit_mindestabstand(self):
        """margin-top:auto schiebt den Verlauf nach unten; den Mindestabstand zum Zusatz hält die Lücke der Kachel (6 px wie vorher der Rand im Zusatz)."""
        regel = "".join(bloecke(alle_stile(), ".dash.kachel>.mv"))   # normalisiert: ohne Leerraum
        self.assertIn("gap:6px", "".join(bloecke(alle_stile(), "body[data-design].dash.kachel")))
        for teil in ("display:block", "margin-top:auto"):
            with self.subTest(teil=teil):
                self.assertIn(teil, regel)


class FehlerkastenEinrichtung(unittest.TestCase):
    """Fehlerkasten der Karte „Erster Start“: Die Karte trennt ihre Teile mit 6 px Lücke; der Kasten hat darum oben und unten 6 px Rand
    (sonst 6 px über und 18 px unter ihm), ein leerer Kasten nimmt keine zweite Lücke über den Knöpfen ein."""

    def test_gleicher_abstand(self):
        css = alle_stile()
        self.assertIn("margin:6px0", "".join(bloecke(css, "#einrichtung#ei-fehler>.fehler")))
        self.assertIn("display:none", "".join(bloecke(css, "#einrichtung#ei-fehler:empty")))
        self.assertIn("gap:6px", "".join(bloecke(css, "body[data-design].dash.kachel")))   # Lücke der Karte, auf die sich die 6 px beziehen


if __name__ == "__main__":
    unittest.main()
