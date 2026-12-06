# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Übersicht anordnen (Wunsch 22.11.2026): Karten der Übersicht ein- und ausblenden und die Reihenfolge wählen, je Gerät (speicher, nicht im Profil,
nicht synchronisiert). Die Leseregel, das Schieben und die Reihe laufen in Node mit erfundenem Speicher; was am DOM hängt, prüfen Ausschnitte."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
PRUEFEN = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen")
STANDARD = ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quote_monat", "monat", "quote_jahr", "jahr", "urlaub", "krank", "freizeit"]   # Entscheidung des Entwicklers 24.11.2026: Heute | Woche direkt unter der Heute-Karte; Auftrag 29.11.2026: jede Quote-Ampel über ihrem Ring
SCHLUESSEL = "ho_uebersicht"


def node(aufruf: str, gespeichert=None, module_aus=(), ho_modus: str = "grenze") -> object:
    """Führt aufruf mit „Übersicht anordnen“ (bereiche.js, Reihe in start.js) und der Karte „Zu tun“ aus; speicher liefert gespeichert
    (Wert unter ho_uebersicht, None = nichts). Rückgabe: {"r": Ergebnis, "werte": Speicher danach}."""
    start, bereiche, grundlage = lesen("seiten/start.js"), lesen("bausteine/bereiche.js"), lesen("grundlage.js")
    konst = [z for z in (start + "\n" + grundlage).splitlines() if z.startswith(("const esc =", "const kl =", "const ZUTUN_ZIEL", "const ZUTUN_RELEASE", "const ZUTUN_TAG", "const QUOTE_KACHELN"))]
    konst += [z for z in bereiche.splitlines() if z.startswith(("const ZUTUN_STUFEN", "const zutunGemerkt", "const zutunSichtbar", "const UEBERSICHT_SPEICHER", "const UEBERSICHT_VOR", "const UEBERSICHT_ALT"))]
    werte = {} if gespeichert is None else {SCHLUESSEL: gespeichert}
    prog = "\n".join([f"const WERTE = {json.dumps(werte)}; const KONFIG = {json.dumps({'module_aus': list(module_aus), 'ho_modus': ho_modus})};",
                      "const speicher = {l: (k, v) => k in WERTE ? WERTE[k] : v, s: (k, v) => { WERTE[k] = v; }};",
                      "const modulAn = n => !KONFIG.module_aus.includes(n); const einOrt = () => ({kein: 'dst', nur: 'ho'})[KONFIG.ho_modus] || '';",
                      "const mitGrenze = () => (KONFIG.ho_modus || 'grenze') === 'grenze';",
                      *konst, block(bereiche, "const UEBERSICHT_KACHELN = ["), block(bereiche, "function zutunVersteckt("),
                      *(block(bereiche, k) for k in ("function uebersichtLesen(", "function uebersichtListe(", "function uebersichtSchieben(")),
                      *(block(start, k) for k in ("function zutunTage(", "function zutunKnopf(", "function zutunMehr(", "function zutunKarte(", "function quoteGruppe(", "function uebersichtReihe(")),
                      f"console.log(JSON.stringify({{r: (() => {aufruf})(), werte: WERTE}}));"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


TEILE = "Object.fromEntries(UEBERSICHT_KACHELN.map(k => k.id).map(id => [id, `<${id}>`]))"


def gruppe(*ids) -> str:
    """Erwartete Hülle der Quote-Kacheln (Entscheidung des Entwicklers 02.12.2026): die Kacheln in der Folge der Anordnung; die Spalte je Zeitraum
    setzt start.css über die Klasse der Kachel (q-monat, q-jahr), darum bleibt die Folge schmal und am Handy wie angeordnet."""
    return '<div class="quote-gruppe">' + "".join(f"<{i}>" for i in ids) + "</div>"


STANDARD_REIHE = "<tag><woche><gleitzeit><zutun><jahreswechsel>" + gruppe("quote_monat", "monat", "quote_jahr", "jahr") + "<urlaub><krank><freizeit>"
KLEIN = {"tag", "woche", "urlaub", "krank", "freizeit"}   # kleine Kacheln, paarweise (23.11.2026, 20:18; seit 24.11.2026 auch „Heute“)


@MIT_NODE
class Leseregel(unittest.TestCase):
    """Gespeichertes wird robust gelesen: nur bekannte Namen, keine Doppelten, neue Karten hängen am Ende an, Unlesbares ist der Standard."""

    def lesen(self, gespeichert):
        """Liefert die Anordnung der Übersicht, wie uebersichtLesen() sie aus dem gespeicherten Wert liest."""
        return node("uebersichtLesen()", gespeichert)["r"]

    def test_nichts_gespeichert_ist_standard(self):
        self.assertEqual(self.lesen(None), {"folge": STANDARD, "aus": []})

    def test_unlesbares_ist_standard(self):
        for wert in ("", "{kaputt", "null", "42", '"text"', "[1,2]", '{"folge": "urlaub", "aus": {"a": 1}}'):
            with self.subTest(wert=wert):
                self.assertEqual(self.lesen(wert), {"folge": STANDARD, "aus": []})

    def test_unbekannte_und_doppelte_fallen_weg_fehlende_haengen_an(self):
        r = self.lesen(json.dumps({"folge": ["krank", "fremd", "urlaub", "krank", 7, None], "aus": ["woche", "woche", "fremd", {}]}))
        self.assertEqual(r["folge"], ["krank", "urlaub"] + [x for x in STANDARD if x not in ("krank", "urlaub")])
        self.assertEqual(r["aus"], ["woche"])

    def test_heute_kommt_vor_diese_woche(self):
        """Entscheidung des Entwicklers 24.11.2026: Die neue Kachel „Heute“ steht auch in gespeicherten Folgen direkt vor „Diese Woche“, nicht am Ende."""
        r = self.lesen(json.dumps({"folge": ["krank", "woche", "urlaub"], "aus": ["gleitzeit"]}))
        self.assertEqual(r["folge"][:4], ["krank", "tag", "woche", "urlaub"])
        self.assertEqual(r["folge"].count("tag"), 1)
        self.assertEqual(r["aus"], ["gleitzeit"])

    def test_heute_schon_gemerkt_bleibt_an_seinem_platz(self):
        r = self.lesen(json.dumps({"folge": ["woche", "krank", "tag"], "aus": []}))
        self.assertEqual(r["folge"][:3], ["woche", "krank", "tag"])

    def test_standard_knopf_speichert_leer(self):
        js = lesen("seiten/einstellungen_aussehen.js")
        self.assertIn('speicher.s(UEBERSICHT_SPEICHER, "")', block(js, "function uebersichtStandard("))


@MIT_NODE
class Schieben(unittest.TestCase):
    """Nach oben/unten tauscht mit der nächsten gelisteten Karte; Karten, deren Modul aus ist, werden übersprungen und bleiben an ihrem Platz."""

    def test_nach_unten(self):
        e = node("uebersichtSchieben('tag', 1)")
        self.assertEqual(json.loads(e["werte"][SCHLUESSEL])["folge"][:3], ["woche", "tag", "gleitzeit"])

    def test_am_rand_nichts(self):
        self.assertEqual(node("uebersichtSchieben('tag', -1)")["werte"], {})
        self.assertEqual(node("uebersichtSchieben('freizeit', 1)")["werte"], {})

    def test_modul_aus_wird_uebersprungen(self):
        e = node("uebersichtSchieben('krank', -1)", module_aus=["urlaub"])
        folge = json.loads(e["werte"][SCHLUESSEL])["folge"]
        self.assertEqual(folge[-4:], ["krank", "urlaub", "jahr", "freizeit"])   # jahr und krank getauscht, urlaub (Modul aus) bleibt an seinem Platz

    def test_ausblenden_bleibt_beim_schieben(self):
        e = node("uebersichtSchieben('krank', -1)", json.dumps({"folge": STANDARD, "aus": ["woche"]}))
        self.assertEqual(json.loads(e["werte"][SCHLUESSEL])["aus"], ["woche"])


@MIT_NODE
class Liste(unittest.TestCase):
    """Die Liste der Einstellungen zeigt nur Karten, die es gibt: Modul an, Quote nur mit zwei Arbeitsorten."""

    def ids(self, **kw):
        """Liefert die Kennungen der Kacheln aus uebersichtListe()."""
        return node("uebersichtListe().map(k => k.id)", **kw)["r"]

    def test_alle_im_standard(self):
        self.assertEqual(self.ids(), STANDARD)

    def test_modul_aus_fehlt(self):
        self.assertEqual(self.ids(module_aus=["gleitzeit", "zutun"]), [x for x in STANDARD if x not in ("gleitzeit", "zutun")])

    def test_ein_ort_ohne_quote(self):
        self.assertNotIn("monat", self.ids(ho_modus="nur"))
        self.assertNotIn("jahr", self.ids(ho_modus="kein"))

    def test_namen_nur_aus_konstanten(self):
        namen = node("UEBERSICHT_KACHELN.map(k => k.name)")["r"]
        self.assertEqual(len(namen), len(STANDARD))
        self.assertTrue(all(isinstance(n, str) and n for n in namen))


@MIT_NODE
class Reihe(unittest.TestCase):
    """Die Übersicht setzt die Karten in der gemerkten Folge, ohne ausgeblendete. Seit Auftrag 29.11.2026 gibt es keine Warnkarte mehr (die Jahres-Ampel
    sagt es). Seit 23.11.2026 (Kacheln paarweise) ohne Hülle: jede Karte steht direkt im Raster, das Raster bildet die Paare
    in der Folge der Anordnung (zwei kleine Kacheln hintereinander), darum stimmt die Lesereihenfolge des Screenreaders mit dem Bild überein."""

    def reihe(self, gespeichert=None, teile=TEILE):
        """Liefert die Reihenfolge der Teile nach der gespeicherten Anordnung."""
        return node(f"uebersichtReihe({teile}, uebersichtLesen())", gespeichert)["r"]

    def test_standard(self):
        self.assertEqual(self.reihe(), STANDARD_REIHE)

    def test_ausblenden_und_verschieben(self):
        """Nicht benachbarte Quote-Kacheln bilden je eine eigene Gruppe: am Computer stehen sie wie vorher über die volle Breite."""
        r = self.reihe(json.dumps({"folge": ["krank", "monat", "urlaub", "jahr"], "aus": ["gleitzeit", "monat"]}))
        self.assertEqual(r, "<krank>" + gruppe("quote_monat") + "<urlaub>" + gruppe("quote_jahr", "jahr") + "<tag><woche><zutun><jahreswechsel><freizeit>")

    def test_ampel_jahr_aus_ring_jahr_rueckt_hoch(self):
        r = self.reihe(json.dumps({"folge": STANDARD, "aus": ["quote_jahr"]}))
        self.assertIn(gruppe("quote_monat", "monat", "jahr"), r)

    def test_ring_monat_aus_ampel_monat_allein_links(self):
        r = self.reihe(json.dumps({"folge": STANDARD, "aus": ["monat"]}))
        self.assertIn(gruppe("quote_monat", "quote_jahr", "jahr"), r)

    def test_leere_spalte_fehlt(self):
        """Ganze Spalte Monat aus: nur die Kacheln Jahr, sie nehmen die volle Breite (start.css: einzige Spalte über :has)."""
        r = self.reihe(json.dumps({"folge": STANDARD, "aus": ["quote_monat", "monat"]}))
        self.assertIn(gruppe("quote_jahr", "jahr"), r)

    def test_ohne_quote_keine_gruppe(self):
        """Ein Arbeitsort und keine Grenze: alle vier Teile leer, dann keine leere Hülle (sonst eine Lücke im Raster)."""
        ohne = TEILE.replace("`<${id}>`", "['quote_monat', 'monat', 'quote_jahr', 'jahr'].includes(id) ? '' : `<${id}>`")
        self.assertNotIn("quote-gruppe", self.reihe(teile=ohne))

    def test_eigene_folge_bleibt(self):
        """Prüfbefund 02.12.2026: Die Gruppe sortiert nicht nach Spalten um, sonst wirkte „Kacheln anpassen“ schmal und am Handy nicht mehr.
        Die Spalte (links Monat, rechts Jahr) setzt am Computer start.css, auch wenn das Jahr in der Anordnung vorn steht."""
        for folge in (["quote_monat", "quote_jahr", "monat", "jahr"], ["quote_jahr", "jahr", "quote_monat", "monat"]):
            with self.subTest(folge=folge):
                self.assertIn(gruppe(*folge), self.reihe(json.dumps({"folge": folge, "aus": []})))

    def test_kachel_traegt_ihren_zeitraum(self):
        """Klasse je Zeitraum an jeder Quote-Kachel (Ring in start.js, Ampel in quoteKachel); daran hängt die Spalte in start.css."""
        start = lesen("seiten/start.js")
        self.assertRegex(start, r'\n    monat: [^\n]*class="card kachel klickbar quote q-monat"')
        self.assertRegex(start, r'\n    jahr: [^\n]*class="card kachel klickbar quote q-jahr"')
        self.assertIn("quote-ampel q-${art} ", block(lesen("bausteine/quote_ampel.js"), "function quoteKachel("))

    def test_alte_anordnung_mit_monatswarnung(self):
        """Bis 26.11.2026 gab es die Warnkarte zum Monat (warnung_monat). Steht der Name in einer gemerkten Anordnung, fällt er still weg: kein Fehler, keine Lücke."""
        alt = json.dumps({"folge": ["warnung_monat", *STANDARD], "aus": ["warnung_monat"]})
        self.assertEqual(node("uebersichtLesen()", alt)["r"], {"folge": STANDARD, "aus": []})
        self.assertEqual(self.reihe(alt), self.reihe())

    def test_keine_huelle_um_kacheln(self):
        """Paare bildet das Raster, nicht eine Hülle: sonst stünden zwei Kacheln je nach Anordnung in einer Box und eine dritte daneben allein."""
        self.assertNotIn("kachel-paar", self.reihe(json.dumps({"folge": ["woche", "gleitzeit", "urlaub", "krank"], "aus": []})))
        self.assertNotIn("KACHEL_PAAR", lesen("seiten/start.js"))

    def test_leere_karte_fehlt(self):
        """Ohne Antwort (z. B. vergangener Zeitraum, keine Grenze) ist eine Ampel leer und fehlt ohne Lücke."""
        ohne = TEILE.replace("`<${id}>`", "id.startsWith('quote_') ? '' : `<${id}>`")
        self.assertNotIn("quote_", self.reihe(teile=ohne))


class KleinOderBreit(unittest.TestCase):
    """Auswahl vom 23.11.2026 (20:18, Bild vom iPhone): reine Zahl-Kacheln (Diese Woche, Urlaub, Krank, Freizeitkonto) sind klein und stehen
    paarweise; Heute, Gleitzeit (Verlauf), die Quote-Ringe, Zu tun, Jahreswechsel und alles mit Knöpfen bleiben breit."""

    def teile(self):
        """Liefert die Teile der Startseite (Name und Zeile) aus seiteStart in start.js."""
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        rumpf = rumpf[rumpf.index("const teile = {"):]
        rumpf = rumpf[:rumpf.index("\n  };")]
        return {z.strip().split(":")[0]: z for z in rumpf.splitlines()[1:] if z.startswith("    ") and not z.startswith("     ")}

    def test_klein_nur_die_zahl_kacheln(self):
        """Steht in der Zeile ein eigener Bauer (z. B. heuteKachel), zählt dessen Quelltext."""
        teile, start = self.teile(), lesen("seiten/start.js")
        self.assertTrue(set(STANDARD) <= set(teile), sorted(teile))
        for id_, zeile in teile.items():
            bauer = re.search(r"\b(\w+Kachel)\(", zeile)
            quelle = block(start, f"function {bauer[1]}(") if bauer and f"function {bauer[1]}(" in start else zeile
            with self.subTest(id=id_):
                self.assertEqual('"klein' in quelle, id_ in KLEIN, zeile[:90])   # "klein" oder "klein k-tag" (Kennklasse für start.css)

    def test_heute_breit_und_alte_klasse_weg(self):
        self.assertIn('class="card kachel heute-karte"', block(lesen("seiten/start.js"), "function heuteKarte("))
        self.assertNotIn("krank-breit", lesen("seiten/start.js"))


class KachelnNachBreite(unittest.TestCase):
    """Raster der Übersicht nach der Breite der Inhaltsspalte (Container), nicht nach Gerät: dieselbe Oberfläche in Web-App, Android, Server (Docker)
    und Windows. Kleine Kacheln stehen in jeder Breite zu zweit (Entscheidung des Entwicklers 24.11.2026: Heute | Woche, Urlaub | Krank), eine übrige
    füllt die Reihe; ab 900 px Spalte auch die breiten Karten je halbe Breite (Heute-Karte | Gleitzeit, Monat | Jahr). Flex mit Umbruch statt festem Raster: die letzte Reihe füllt sich immer (keine Lücke), und die Reihenfolge bleibt die der Anordnung."""

    @classmethod
    def setUpClass(cls):
        """Liest die Stile aller Themen und start.css."""
        from test_design import alle_stile
        cls.css = alle_stile()
        cls.start = norm(lesen("seiten/start.css"))

    def test_raster_ist_flex_mit_container(self):
        self.assertIn(".dash{display:flex;flex-wrap:wrap;", self.css)
        self.assertIn("container:uebersicht/inline-size", self.css)
        self.assertNotRegex(self.start, r"\.dash\{[^}]*dense")   # dense nur in der Quote-Gruppe (Spalten je Zeitraum)

    def test_handy_paarweise_uebrige_volle_breite(self):
        self.assertIn(".dash>*{flex:11100%", self.css)                                    # breit: eigene Reihe
        self.assertIn(".dash>.klein{flex-basis:calc(50%-var(--karte-luecke))", self.css)  # zwei je Reihe; Wachsen füllt die Reihe einer übrigen

    def test_tablet_und_rechner_nach_spaltenbreite(self):
        self.assertNotIn("calc(100%/3-var(--karte-luecke))", self.start)                 # nie drei oder vier kleine nebeneinander
        self.assertNotIn("calc(25%-var(--karte-luecke))", self.start)
        self.assertIn("@containeruebersicht(min-width:860px){.dash>:not(#einrichtung,.breit,.anordnen-link,.quote-gruppe){flex-basis:calc(50%-var(--karte-luecke))}", self.css)   # Quoten und Ampeln als eine Gruppe über die volle Breite (02.12.2026)

    def test_quote_gruppe_zwei_spalten_auf_ganzen_pixeln(self):
        """Entscheidung des Entwicklers 02.12.2026: schmal alle Quote-Kacheln untereinander in der Folge der Anordnung; ab 860 px Spalte fest links Monat,
        rechts Jahr (Klasse der Kachel), das Raster füllt jede Spalte von oben (dense), Reihen gemeinsam. Fehlt ein Zeitraum ganz, nimmt der andere die volle
        Breite. Die linke Spalte ist auf ganze Pixel abgerundet, die rechte nimmt den Rest (keine halben Pixel)."""
        self.assertIn(".quote-gruppe{display:grid;gap:var(--karte-luecke)}", self.start)
        breit = re.search(r"@containeruebersicht\(min-width:860px\)\{(\.quote-gruppe\{.*?\}\})", self.start)
        self.assertTrue(breit, "Regel ab 860 px für die Quote-Gruppe fehlt")
        self.assertIn("grid-template-columns:round(down,(100%-var(--karte-luecke))/2,1px)1fr;grid-auto-flow:rowdense", breit[1])
        self.assertIn(".q-monat{grid-column:1}.q-jahr{grid-column:2}", breit[1])
        self.assertIn(".quote-gruppe:not(:has(>.q-jahr))>*,.quote-gruppe:not(:has(>.q-monat))>*{grid-column:1/-1}", breit[1])

    def test_grosse_schrift_wieder_untereinander(self):
        """Mindestbreite in em: wächst die Schrift (130 %, 200 %), passt keine zweite Kachel mehr daneben, statt dass Text überläuft."""
        self.assertRegex(self.css, r"\.dash>\.klein\{[^}]*min-width:min\(100%,\d+(\.\d+)?em\)")
        # die Zahl bricht nie mitten im Wort („24 Tag|e“, Prüfbefund 24.11.2026; die alte Regel .klein>b verlor gegen die spätere .kachel>b), sie wird kleiner
        self.assertRegex(self.css, r"\.dash\.kachel>b\{font-size:min\(34px,\d+cqi\)[^}]*overflow-wrap:normal\}")
        self.assertNotRegex(self.css, r"\.kachel>b\{[^}]*overflow-wrap:anywhere")

    def test_alte_raster_regeln_weg(self):
        for alt in ("kachel-paar", "krank-breit", "grid-template-columns:repeat(4,1fr)"):
            self.assertNotIn(alt, self.start, alt)

    def test_band_nicht_auf_der_uebersicht(self):
        self.assertIn("body[data-seite=start]#stempel-banner{display:none}", self.css)


def norm(text: str) -> str:
    """CSS ohne Leerraum (wie test_design.norm, Kommentare stören die Muster hier nicht)."""
    return "".join(text.split())


@MIT_NODE
class HeuteOrte(unittest.TestCase):
    """„Heute eingetragen · HO 07:11 · Büro –“ sah wie ein Fehler aus (23.11.2026): Mit zwei Arbeitsorten fällt ein leerer Ort weg, sind beide leer,
    bleibt der Text wie bisher; mit einem Arbeitsort („nur HO“ / „kein HO“) bleibt „Arbeitszeit …“."""

    def orte(self, ho, dst, ho_modus="grenze"):
        """Liefert den Text zu den Orten Homeoffice und Büro, wie orteText() in grundlage.js ihn bildet."""
        zeile = next(z for z in lesen("grundlage.js").splitlines() if z.startswith("const orteText"))
        prog = (f"const einOrt = () => ({{kein: 'dst', nur: 'ho'}})[{json.dumps(ho_modus)}] || ''; {zeile}\n"
                f"console.log(JSON.stringify(orteText({json.dumps(ho)}, {json.dumps(dst)})));")
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    def test_buero_null_faellt_weg(self):
        self.assertEqual(self.orte("07:11", ""), "HO\u00a007:11")

    def test_ho_null_faellt_weg(self):
        self.assertEqual(self.orte("", "05:00"), "Büro\u00a005:00")

    def test_beide(self):
        self.assertEqual(self.orte("07:11", "01:00"), "HO\u00a007:11 · Büro\u00a001:00")

    def test_beide_leer_wie_bisher(self):
        """Ort und Wert sind je eine Angabe (geschütztes Leerzeichen, Umbruchregel 24.11.2026): „HO –“ stand sonst allein in der nächsten Zeile."""
        self.assertEqual(self.orte("", ""), "HO\u00a0– · Büro\u00a0–")

    def test_ein_arbeitsort_wie_bisher(self):
        self.assertEqual(self.orte("07:11", "", "nur"), "Arbeitszeit 07:11")
        self.assertEqual(self.orte("", "", "kein"), "Arbeitszeit –")


ROT = {"id": "abgleich-fehler", "stufe": "rot", "text": "Synchronisieren fehlgeschlagen.", "knopf": "Öffnen", "ziel": "#/sync"}
GELB = {"id": "tage-fehlen", "stufe": "gelb", "text": "3 Tage ohne Eintrag.", "knopf": "Monat", "ziel": "#/monat"}


@MIT_NODE
class ZuTunAus(unittest.TestCase):
    """„Zu tun“ ausgeblendet heißt ganz aus (Entscheidung 23.11.2026): auch keine roten Einträge oben auf der Übersicht.
    Die Warnungen an den Quoten-Karten bleiben, weil die Übersicht die Antwort von GET /api/zutun dann gar nicht erst holt (test_bereiche)."""

    def karte(self, eintraege):
        """Liefert das HTML der Zu-tun-Karte für die Einträge."""
        return node(f"zutunKarte({json.dumps({'eintraege': eintraege})})")["r"]

    def test_karte_zeigt_alle(self):
        html = self.karte([ROT, GELB])
        self.assertIn('data-zutun="abgleich-fehler"', html)
        self.assertIn('data-zutun="tage-fehlen"', html)

    def test_kein_rot_oben(self):
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertNotIn("rotOben", rumpf)
        self.assertNotIn("zutunKarte(zt, true)", rumpf)
        self.assertNotIn("nurRot", lesen("seiten/start.js"))

    def test_ausgeblendet_nur_in_der_reihe(self):
        """Die Karte selbst fällt wie jede andere über uebersichtReihe weg."""
        teile = {"zutun": "<zutun>", "krank": "<krank>"}
        r = node(f"uebersichtReihe({json.dumps(teile)}, {{folge: ['zutun', 'krank'], aus: ['zutun']}})")["r"]
        self.assertEqual(r, "<krank>")



@MIT_NODE
class ZuTunTage(unittest.TestCase):
    """Mehrere fehlende Tage (Auftrag A7, 25.11.2026): je Tag ein Sprung zur Seite Tag; nur gültige Daten, keine eigenen Listenpunkte
    (zutunWeg zählt „#zutun li“ für die Zahl am Symbol)."""

    def karte(self, tage):
        """Liefert das HTML der Zu-tun-Karte für einen gelben Eintrag mit fehlenden Tagen."""
        return node(f"zutunKarte({json.dumps({'eintraege': [{**GELB, 'fehlend': tage}]})})")["r"]

    def test_je_tag_ein_link(self):
        html = self.karte(["2031-06-09", "2031-06-10"])
        self.assertIn('href="#/tag/2031-06-09/bearbeiten"', html)
        self.assertIn('href="#/tag/2031-06-10/bearbeiten"', html)
        self.assertIn("Mo 09.06.", html)
        self.assertEqual(html.count("<li"), 1)

    def test_ungueltige_werte_fallen_weg(self):
        html = self.karte(["2031-06-09", "<img src=x>", "../x", 5, "2031-6-1"])
        self.assertIn('href="#/tag/2031-06-09/bearbeiten"', html)
        self.assertNotIn("<img", html)
        self.assertEqual(html.count('href="#/tag/'), 1)

    def test_ab_neun_tagen_die_letzten_acht_und_alle_tage(self):
        """Viele fehlende Tage machen die Karte am Handy sehr hoch: sichtbar bleiben die letzten 8, die älteren stehen verborgen davor,
        der Knopf „Alle Tage“ klappt sie auf (zutunAlleTage). Bei genau 8 Tagen gibt es nichts aufzuklappen."""
        tage = [f"2031-06-{t:02d}" for t in range(2, 24)]                  # 22 Tage, wie im Zustand start/zutun-tage
        html = self.karte(tage)
        self.assertEqual(html.count('href="#/tag/'), 22)
        self.assertEqual(html.count("<a hidden "), 14)
        self.assertIn('<a hidden class="btn" href="#/tag/2031-06-15/bearbeiten"', html)
        self.assertIn('<a class="btn" href="#/tag/2031-06-16/bearbeiten"', html)
        self.assertRegex(html, r'<button type="button" class="btn zt-alle" data-klick="zutunAlleTage"[^>]*>Alle Tage \(22\)</button></div>')
        acht = self.karte(tage[:8])
        self.assertNotIn("hidden", acht)
        self.assertNotIn("zutunAlleTage", acht)

    def test_alle_tage_klappt_auf(self):
        start = lesen("seiten/start.js")
        auf = block(start, "function zutunAlleTage(")
        for teil in ('$("#zutun .zt-tage")', "a.hidden = false", '.querySelector(".zt-alle")', ".focus()"):
            self.assertIn(teil, auf)
        self.assertIn(".dash .zutun .zt-tage>a[hidden]{display:none}", lesen("seiten/start.css"))   # .knoepfe>.btn setzt display
        self.assertIn("zutunAlleTage", lesen("anlauf.js").split("const AKTIONEN = {", 1)[1].split("};", 1)[0])

    def test_ohne_tage_wie_bisher(self):
        self.assertNotIn("zt-tage", node(f"zutunKarte({json.dumps({'eintraege': [GELB]})})")["r"])

class Quelltext(unittest.TestCase):
    """Karte in Einstellungen → Aussehen, Bedienung (44 px, aria mit Kachelname), Aktionen, Speicher nur auf dem Gerät, Prüf-Zustände."""

    def setUp(self):
        """Liest einstellungen_aussehen.js."""
        self.aussehen = lesen("seiten/einstellungen_aussehen.js")

    def test_karte_in_aussehen(self):
        self.assertIn("${uebersichtKarte()}", block(self.aussehen, "async function einstAussehen("))
        karte = block(self.aussehen, "function uebersichtKarte(")
        for teil in ('aria-label="${k.name} zeigen"', 'aria-label="${k.name} nach oben"', 'aria-label="${k.name} nach unten"',
                     'data-wechsel="uebersichtZeigen"', 'kl("uebersichtHoch", k.id)', 'kl("uebersichtRunter", k.id)', 'kl("uebersichtStandard")', "Kacheln anpassen"):
            with self.subTest(teil=teil):
                self.assertIn(teil, karte)

    def test_aktionen(self):
        anlauf = lesen("anlauf.js").splitlines()
        aktionen = next(z for z in anlauf if z.startswith("const AKTIONEN"))
        wechsel = next(z for z in anlauf if z.startswith("const WECHSEL"))
        for n in ("uebersichtHoch", "uebersichtRunter", "uebersichtStandard"):
            self.assertIn(n, aktionen)
        self.assertIn("uebersichtZeigen", wechsel)

    def test_knoepfe_44_px(self):
        self.assertRegex(lesen("seiten/einstellungen.css"), r"\.anordnen button\{[^}]*min-width:44px[^}]*min-height:44px")

    def test_knopf_auf_der_uebersicht(self):
        """Knopf „Kacheln anpassen“ unten auf der Übersicht (Entscheidung des Entwicklers 24.11.2026, vorher „Anordnen“): leise, mit Symbol, 44 px,
        führt zur Karte in Einstellungen → Aussehen."""
        start = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertIn('href="#/einstellungen/aussehen/anordnen"', start)
        self.assertIn("${ANPASSEN_SYMBOL}Kacheln anpassen</a>", start)
        self.assertNotIn("Anordnen</a>", start)
        self.assertIn('aria-hidden="true"', block(lesen("seiten/start.js"), "const ANPASSEN_SYMBOL"))
        self.assertRegex(lesen("seiten/start.css"), r"\.anordnen-link a\{[^}]*min-height:44px")
        aussehen = block(lesen("seiten/einstellungen_aussehen.js"), "async function einstAussehen(")
        self.assertIn('hashTeile()[2] === "anordnen"', aussehen)
        self.assertIn("uebersichtAnordnenZeigen", aussehen)

    def test_nur_auf_dem_geraet(self):
        """ho_uebersicht steht nur in der Oberfläche, nie im Rechenkern, Server oder in der Synchronisierung."""
        for name in os.listdir(os.path.join(WEB, "..")):
            if name.endswith(".py"):
                with open(os.path.join(WEB, "..", name), encoding="utf-8") as f:
                    self.assertNotIn(SCHLUESSEL, f.read(), name)

    def test_rechner_gleitzeit_neben_heute_karte(self):
        """Rechner (Inhaltsspalte ab 860 px): Heute-Karte | Gleitzeit, darunter Heute | Woche (Entscheidung des Entwicklers 24.11.2026). Nur wenn Heute, Woche und
        Gleitzeit wie im Standard direkt hintereinander stehen, rückt Gleitzeit per order nach vorn; eine eigene Anordnung bleibt unberührt."""
        css = lesen("seiten/start.css")
        regel = re.search(r"@container uebersicht \(min-width:860px\)\{(.*)\}\s*$", css, re.M)
        self.assertTrue(regel, "Regel ab 860 px fehlt")
        self.assertIn(".heute-karte+.k-tag+.k-woche+.k-gleitzeit{order:-1}", regel.group(1))
        self.assertRegex(regel.group(1), r"\.dash>:is\([^)]*\.heute-karte[^)]*\)\{order:-2\}")
        self.assertIn(":not(#einrichtung,.breit,.anordnen-link,.quote-gruppe)", regel.group(1))   # Karten mit Knöpfen (Zu tun), Quoten und Ampeln (Gruppe) ganz breit, die Paare dahinter bleiben
        # ohne diese Folge (Gleitzeit aus, eigene Anordnung) ist die Heute-Karte ganz breit, sonst verschöben sich alle Paare (Prüfbefund 24.11.2026)
        self.assertIn('.dash:not(:has(.heute-karte+.k-tag+.k-woche+.k-gleitzeit))>.heute-karte:not(#einrichtung),body[data-ohne~="gleitzeit"] .dash>.heute-karte:not(#einrichtung){flex-basis:100%}', css)
        start = lesen("seiten/start.js")
        for k in ("k-tag", "k-woche", "k-gleitzeit"):
            with self.subTest(klasse=k):
                self.assertIn(f'{k}"', start)

    def test_zustaende(self):
        with open(os.path.join(PRUEFEN, "zustaende", "start.mjs"), encoding="utf-8") as f:
            text = f.read()
            self.assertIn('"start/angeordnet"', text)
            self.assertIn('"start/anordnen-knopf"', text)
        with open(os.path.join(PRUEFEN, "zustaende", "einstellungen.mjs"), encoding="utf-8") as f:
            self.assertIn('"einstellungen/aussehen-anordnen"', f.read())


class KeinSprung(unittest.TestCase):
    """Kein Sprung nach „Kacheln anpassen“ (Auftrag 25.11.2026, A4). Ursache: Jede Wahl auf „Aussehen“ (Akzentfarbe, Farbe, „Zurück zum Standard“)
    rief zeigen() auf; die Adresse stand noch auf …/aussehen/anordnen, also scrollte window.nachher wieder zur Karte, und das Neuzeichnen
    setzte den Fokus auf body. Jetzt wirkt eine Wahl nur über darstellung() (CSS-Variablen), und die Adresse verliert …/anordnen nach dem Sprung."""

    def setUp(self):
        """Liest einstellungen_aussehen.js."""
        self.js = lesen("seiten/einstellungen_aussehen.js")

    def test_wahl_zeichnet_nicht_neu(self):
        for name in ("function seiteDarstellung(", "function akzentStandard("):
            with self.subTest(name):
                rumpf = block(self.js, name)
                self.assertIn("darstellung();", rumpf)
                self.assertNotIn("zeigen(", rumpf)
        self.assertIn("wahlZeigen(g, b.dataset.v)", block(self.js, "function seiteDarstellung("))
        self.assertIn('wahlZeigen($("#inhalt [data-n=akzent]"), AKZENT_VORGABE)', block(self.js, "function akzentStandard("))

    def test_anordnen_vergisst_den_abschnitt(self):
        """Nach dem Sprung die schlichte Adresse ohne Verlaufseintrag; zeigen.letzte gleich, sonst gälte das nächste Neuzeichnen als Seitenwechsel."""
        rumpf = block(self.js, "function uebersichtAnordnenZeigen(")
        self.assertIn('history.replaceState(history.state, "", AUSSEHEN_ADRESSE); zeigen.letzte = location.hash;', rumpf)
        self.assertLess(rumpf.index("replaceState"), rumpf.index("ueberschriftZeigen("))
        self.assertIn('const AUSSEHEN_ADRESSE = "#/einstellungen/aussehen";', self.js)



class HeuteKarteGleicheHoehe(unittest.TestCase):
    """Rechner: Die Heute-Karte steht neben der Gleitzeit-Kachel und hat dieselbe Höhe (Entscheidung des Entwicklers 29.11.2026);
    die Knöpfe bleiben direkt unter dem Text, die freie Fläche liegt unten in der Karte."""

    def test_karte_wird_gestreckt_knoepfe_bleiben_oben(self):
        css = lesen("seiten/start.css")
        self.assertNotRegex(css, r"\.heute-karte\{[^}]*align-self:flex-start")     # sonst kürzer als die Gleitzeit-Kachel
        self.assertNotRegex(css, r"\.heute-karte \.knoepfe\{[^}]*margin-top:auto")  # sonst Leerraum zwischen Text und Knöpfen

if __name__ == "__main__":
    unittest.main()
