# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Übersicht anordnen (Wunsch 22.11.2026): Karten des Live-Stands ein- und ausblenden und die Reihenfolge wählen, je Gerät (speicher, nicht im Profil,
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
from tests.testhilfen import node_json  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
PRUEFEN = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen")
STANDARD = ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quotekarte_monat", "quotekarte_jahr", "urlaub", "krank", "freizeit"]   # Entscheidung des Entwicklers 24.11.2026: Heute | Woche direkt unter der Heute-Karte; Plan 09.12.2026 (D2): Ampel und Ring je Zeitraum eine Karte
SCHLUESSEL = "ho_uebersicht"


def node(aufruf: str, gespeichert=None, module_aus=(), ho_modus: str = "grenze") -> object:
    """Führt aufruf mit „Übersicht anordnen“ (bereiche.js, Reihe in start.js) und der Karte „Zu tun“ aus; speicher liefert gespeichert
    (Wert unter ho_uebersicht, None = nichts). Rückgabe: {"r": Ergebnis, "werte": Speicher danach}."""
    start, bereiche, grundlage = lesen("seiten/start.js"), lesen("bausteine/bereiche.js"), lesen("grundlage.js")
    konst = [z for z in (start + "\n" + grundlage).splitlines() if z.startswith(("const esc =", "const kl =", "const ZUTUN_ZIEL", "const ZUTUN_RELEASE", "const ZUTUN_TAG", "const ZUTUN_DRINGEND", "const QUOTE_KACHELN", "const UEBERSICHT_GRUPPEN", "const GRUPPE_KARTE", "const gruppeVon", "const kachelDa"))]
    konst += [z for z in bereiche.splitlines() if z.startswith(("const ZUTUN_STUFEN", "const zutunGemerkt", "const zutunSichtbar", "const UEBERSICHT_SPEICHER", "const UEBERSICHT_VOR", "const UEBERSICHT_ALT", "const UEBERSICHT_TEILE"))]
    werte = {} if gespeichert is None else {SCHLUESSEL: gespeichert}
    prog = "\n".join([f"const WERTE = {json.dumps(werte)}; const KONFIG = {json.dumps({'module_aus': list(module_aus), 'ho_modus': ho_modus})};",
                      "const speicher = {l: (k, v) => k in WERTE ? WERTE[k] : v, s: (k, v) => { WERTE[k] = v; }};",
                      "const modulAn = n => !KONFIG.module_aus.includes(n); const einOrt = () => ({kein: 'dst', nur: 'ho'})[KONFIG.ho_modus] || '';",
                      "const mitGrenze = () => (KONFIG.ho_modus || 'grenze') === 'grenze';",
                      *konst, block(bereiche, "const UEBERSICHT_KACHELN = ["),
                      *(block(bereiche, k) for k in ("function uebersichtLesen(", "function uebersichtListe(", "function uebersichtSchieben(", "function uebersichtFolgeSetzen(")),
                      *(block(start, k) for k in ("function zutunStufe(", "function zutunTage(", "function zutunKnopf(", "function zutunMehr(", "function zutunKarte(", "function zutunMitVersion(", "function zutunErlaubnis(", "function uebersichtReihe(")),
                      f"console.log(JSON.stringify({{r: (() => {aufruf})(), werte: WERTE}}));"])
    return node_json(prog)


TEILE = "Object.fromEntries(UEBERSICHT_KACHELN.map(k => k.id).map(id => [id, `<${id}>`]))"


def gruppe(name: str, *ids) -> str:
    """Erwartete Hülle einer Gruppe (Plan 09.12.2026, D1): Kennzahlen, Quote, Konten (diese als eine Karte) mit der Anzahl ihrer Kacheln; die Kacheln in
    der Folge der Anordnung, Spalten je Reihe setzt start.css."""
    karte = "card kachel " if name == "konten" else ""
    return f'<div class="{karte}kachelreihe kachelreihe-{name}" data-stil="--anzahl:{len(ids)}">' + "".join(f"<{i}>" for i in ids) + "</div>"


STANDARD_REIHE = (gruppe("kennzahlen", "tag", "woche", "gleitzeit") + "<zutun><jahreswechsel>" + gruppe("quote", "quotekarte_monat", "quotekarte_jahr")
                  + gruppe("konten", "urlaub", "krank", "freizeit"))


@MIT_NODE
class Leseregel(unittest.TestCase):
    """Gespeichertes wird robust gelesen: nur bekannte Namen, keine Doppelten, neue Karten hängen am Ende an, Unlesbares ist der Standard."""

    def lesen(self, gespeichert):
        """Liefert die Anordnung des Live-Stands, wie uebersichtLesen() sie aus dem gespeicherten Wert liest."""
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
        self.assertEqual(folge[-4:], ["krank", "urlaub", "quotekarte_jahr", "freizeit"])   # Quote Jahr und krank getauscht, urlaub (Modul aus) bleibt an seinem Platz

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
        self.assertNotIn("quotekarte_monat", self.ids(ho_modus="nur"))   # ein Ort und ohne Grenze: weder Ring noch Ampel
        self.assertNotIn("quotekarte_jahr", self.ids(ho_modus="kein"))

    def test_namen_nur_aus_konstanten(self):
        namen = node("UEBERSICHT_KACHELN.map(k => k.name)")["r"]
        self.assertEqual(len(namen), len(STANDARD))
        self.assertTrue(all(isinstance(n, str) and n for n in namen))


@MIT_NODE
class Reihe(unittest.TestCase):
    """Der Live-Stand setzt die Karten in der gemerkten Folge, ohne ausgeblendete. Seit Auftrag 29.11.2026 gibt es keine Warnkarte mehr (die Jahres-Ampel
    sagt es). Seit Plan 09.12.2026 (D1) stehen benachbarte Kacheln einer Gruppe in einer Hülle (Kennzahlen, Quote, Konten); umsortiert wird nicht, darum
    stimmt die Lesereihenfolge des Screenreaders mit dem Bild überein."""

    def reihe(self, gespeichert=None, teile=TEILE, **kw):
        """Liefert die Reihenfolge der Teile nach der gespeicherten Anordnung."""
        return node(f"uebersichtReihe({teile}, uebersichtLesen())", gespeichert, **kw)["r"]

    def test_standard(self):
        self.assertEqual(self.reihe(), STANDARD_REIHE)

    def test_ausblenden_und_verschieben(self):
        """Nicht benachbarte Kacheln einer Gruppe bilden je eine eigene Hülle."""
        r = self.reihe(json.dumps({"folge": ["krank", "quotekarte_monat", "urlaub", "quotekarte_jahr"], "aus": ["gleitzeit", "woche"]}))
        self.assertEqual(r, gruppe("konten", "krank") + gruppe("quote", "quotekarte_monat") + gruppe("konten", "urlaub") + gruppe("quote", "quotekarte_jahr")
                         + gruppe("kennzahlen", "tag") + "<zutun><jahreswechsel>" + gruppe("konten", "freizeit"))

    def test_modul_aus_nicht_in_der_huelle(self):
        """Modul aus: die Kachel fehlt ganz, sonst zählte die Hülle eine Spalte zu viel (--anzahl)."""
        self.assertIn(gruppe("kennzahlen", "tag", "gleitzeit"), self.reihe(module_aus=["woche"]))

    def test_ohne_quote_keine_gruppe(self):
        """Ein Arbeitsort und keine Grenze: beide Quote-Karten leer, dann keine leere Hülle (sonst eine Lücke)."""
        ohne = TEILE.replace("`<${id}>`", "id.startsWith('quotekarte_') ? '' : `<${id}>`")
        self.assertNotIn("kachelreihe-quote", self.reihe(teile=ohne))

    def test_eigene_folge_bleibt(self):
        """Prüfbefund 02.12.2026: Die Gruppe sortiert nicht um, sonst wirkte „Kacheln anpassen“ schmal und am Handy nicht mehr."""
        folge = ["quotekarte_jahr", "quotekarte_monat"]
        self.assertIn(gruppe("quote", *folge), self.reihe(json.dumps({"folge": folge, "aus": []})))

    def test_kachel_traegt_ihren_zeitraum(self):
        """Klasse je Zeitraum an jeder Quote-Karte (quoteKarte in start.js)."""
        self.assertIn('class="card kachel klickbar quote q-${art}"', block(lesen("seiten/start.js"), "function quoteKarte("))

    def test_alte_anordnung_mit_monatswarnung(self):
        """Bis 26.11.2026 gab es die Warnkarte zum Monat (warnung_monat). Steht der Name in einer gemerkten Anordnung, fällt er still weg: kein Fehler, keine Lücke."""
        alt = json.dumps({"folge": ["warnung_monat", *STANDARD], "aus": ["warnung_monat"]})
        self.assertEqual(node("uebersichtLesen()", alt)["r"], {"folge": STANDARD, "aus": []})
        self.assertEqual(self.reihe(alt), self.reihe())

    def test_alte_paar_huelle_weg(self):
        """Die Hülle „kachel-paar“ (bis 23.11.2026) kommt nicht wieder."""
        self.assertNotIn("kachel-paar", self.reihe(json.dumps({"folge": ["woche", "gleitzeit", "urlaub", "krank"], "aus": []})))
        self.assertNotIn("KACHEL_PAAR", lesen("seiten/start.js"))

    def test_leere_karte_fehlt(self):
        """Ohne Ring und ohne Ampel ist eine Quote-Karte leer und fehlt ohne Lücke."""
        ohne = TEILE.replace("`<${id}>`", "id === 'quotekarte_jahr' ? '' : `<${id}>`")
        self.assertIn(gruppe("quote", "quotekarte_monat"), self.reihe(teile=ohne))


class KleinOderBreit(unittest.TestCase):
    """Auswahl vom 23.11.2026 (20:18, Bild vom iPhone): reine Zahl-Kacheln (Diese Woche, Urlaub, Krank, Freizeitkonto) sind klein und stehen
    paarweise; Heute, Gleitzeit (Verlauf), die Quote-Ringe, Zu tun, Jahreswechsel und alles mit Knöpfen bleiben breit."""

    def teile(self):
        """Liefert die Teile der Startseite (Name und Zeile) aus seiteStart in start.js."""
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        rumpf = rumpf[rumpf.index("const teile = {"):]
        rumpf = rumpf[:rumpf.index("\n  };")]
        return {z.strip().split(":")[0]: z for z in rumpf.splitlines()[1:] if z.startswith("    ") and not z.startswith("     ")}

    def test_keine_klasse_klein(self):
        """Seit Welle 3 (10.12.2026) bilden Reihen in start.css die Breiten, die Klasse klein hat keine Regel mehr. Steht in der Zeile
        ein eigener Bauer (z. B. heuteKachel), zählt dessen Quelltext."""
        teile, start = self.teile(), lesen("seiten/start.js")
        self.assertTrue(set(STANDARD) <= set(teile), sorted(teile))
        for id_, zeile in teile.items():
            bauer = re.search(r"\b(\w+Kachel)\(", zeile)
            quelle = block(start, f"function {bauer[1]}(") if bauer and f"function {bauer[1]}(" in start else zeile
            with self.subTest(id=id_):
                self.assertNotIn('"klein', quelle, zeile[:90])

    def test_heute_breit_und_alte_klasse_weg(self):
        self.assertIn('class="card kachel heute-karte"', block(lesen("seiten/start.js"), "function heuteKarte("))
        self.assertNotIn("krank-breit", lesen("seiten/start.js"))


class KachelnNachBreite(unittest.TestCase):
    """Layout des Live-Stands nach der Breite der Inhaltsspalte (Container), nicht nach Gerät: dieselbe Oberfläche in Web-App, Android, Server (Docker)
    und Windows. Seit Plan 09.12.2026 (D1, Skizzen): Hauptkarte Heute über die volle Breite, Kennzahlen schmal Heute | Woche und Gleitzeit darunter, ab 860 px
    zu dritt; Quote je Zeitraum eine Karte, ab 860 px Monat | Jahr; Konten als eine Karte mit drei Spalten. Alles über Token in einem Block von start.css."""

    @classmethod
    def setUpClass(cls):
        """Liest die Stile aller Themen und start.css."""
        from test_design import alle_stile
        cls.css = alle_stile()
        cls.start = norm(lesen("seiten/start.css"))

    def test_raster_ist_flex_mit_container(self):
        self.assertIn(".dash{display:flex;flex-wrap:wrap;", self.css)
        self.assertIn("container:uebersicht/inline-size", self.css)
        self.assertNotRegex(self.start, r"\.dash\{[^}]*dense")

    def test_karten_untereinander_gruppen_als_reihe(self):
        self.assertIn(".dash>*{flex:11100%", self.css)                                    # Karten und Gruppen je eine Reihe
        self.assertIn(".dash>.kachelreihe{display:flex;flex-wrap:wrap;justify-content:space-between;gap:var(--luecke)}", self.start)

    def test_spalten_ueber_token(self):
        schmal = re.search(r"\.dash>\*\{(--start-hero-spalten:[^}]*)\}", self.start)[1]
        breit = re.search(r"@containeruebersicht\(min-width:860px\)\{\.dash>\*\{([^}]*)\}", self.start)[1]
        for token, wert_schmal, wert_breit in (("--start-kennzahlen", "2", "3"), ("--start-quote", "1", "2"), ("--start-konten", "3", None)):
            self.assertIn(f"{token}:{wert_schmal}", schmal)
            if wert_breit:
                self.assertIn(f"{token}:{wert_breit}", breit)

    def test_ganze_pixel_und_rest_am_rand(self):
        """Jede Kachel abgerundet auf ganze Pixel, die letzte nimmt den Rest; große Schrift: allein in der Reihe statt Lücke."""
        self.assertIn("--breite:round(down,calc((100%-(var(--k)-1)*var(--luecke))/var(--k)),1px)", self.start)
        self.assertIn("flex:00max(var(--breite),min(100%,(var(--min)-var(--breite))*9999))", self.start)
        self.assertIn(".dash>.kachelreihe>:last-child{flex-grow:1}", self.start)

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
    """„Zu tun“ ausgeblendet heißt ganz aus (Entscheidung 23.11.2026): auch keine roten Einträge oben auf dem Live-Stand.
    Die Warnungen an den Quoten-Karten bleiben, weil der Live-Stand die Antwort von GET /api/zutun dann gar nicht erst holt (test_bereiche)."""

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
        self.assertEqual(r, gruppe("konten", "krank"))


@MIT_NODE
class ZuTunTage(unittest.TestCase):
    """Mehrere fehlende Tage (Auftrag A7, 25.11.2026): je Tag ein Sprung zur Seite Tag; nur gültige Daten, keine eigenen Listenpunkte
    (zutunWeg zählt „.zutun li“ für die Zahl am Symbol)."""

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
        """Knopf „Kacheln anpassen“ unten auf dem Live-Stand (Entscheidung des Entwicklers 24.11.2026, vorher „Anordnen“): leise, mit Symbol, 44 px,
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

    def test_hauptkarte_ganz_oben_ueber_die_volle_breite(self):
        """Plan 09.12.2026 (D1): die Heute-Karte steht vor allen Gruppen und hat keinen Partner mehr (die alte Regel Heute-Karte | Gleitzeit ist weg)."""
        css = lesen("seiten/start.css")
        self.assertNotIn(".heute-karte+.k-tag+.k-woche+.k-gleitzeit", css)
        self.assertIn("grid-template-columns:var(--start-hero-spalten)", css)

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

@MIT_NODE
class Ziehen(unittest.TestCase):
    """D9 (Plan 09.12.2026): Am Rechner zieht man die Karte am Griff; danach gilt die Folge der Liste. Karten, deren Modul aus ist, behalten ihren Platz."""

    def test_folge_der_liste_gilt(self):
        e = node("uebersichtFolgeSetzen(['woche', 'gleitzeit', 'tag', ...uebersichtListe().map(k => k.id).slice(3)])")
        self.assertTrue(e["r"])
        self.assertEqual(json.loads(e["werte"][SCHLUESSEL])["folge"][:4], ["woche", "gleitzeit", "tag", "zutun"])

    def test_modul_aus_bleibt_an_seinem_platz(self):
        e = node("uebersichtFolgeSetzen((ids => [ids.at(-1), ...ids.slice(0, -1)])(uebersichtListe().map(k => k.id)))", module_aus=["urlaub"])
        folge = json.loads(e["werte"][SCHLUESSEL])["folge"]
        self.assertEqual(folge[0], "freizeit")
        self.assertEqual(folge.index("urlaub"), STANDARD.index("urlaub"))

    def test_fremde_oder_fehlende_karte_nichts(self):
        self.assertEqual(node("uebersichtFolgeSetzen(['tag', 'woche'])")["werte"], {})
        self.assertEqual(node("uebersichtFolgeSetzen([...uebersichtListe().map(k => k.id).slice(1), 'gibtsnicht'])")["werte"], {})


# Attrappe für uebersichtZiehen: Liste mit drei Zeilen (je 52 px hoch), Griff der ersten Zeile; Ereignisse werden von Hand ausgelöst.
ZIEH_ATTRAPPE = """
const AUFRUFE = {gesetzt: [], neu: 0}, HOERER = {griff: {}, dokument: {}};
const uebersichtFolgeSetzen = ids => { AUFRUFE.gesetzt.push(ids); return false; }, uebersichtNeu = () => { AUFRUFE.neu++; };
const hoerer = ziel => ({addEventListener: (t, f) => { ziel[t] = f; }, removeEventListener: (t, f) => { if (ziel[t] === f) delete ziel[t]; }});
const document = hoerer(HOERER.dokument);
const liste = {children: [], insertBefore(z, vor) { this.children.splice(this.children.indexOf(z), 1); this.children.splice(vor ? this.children.indexOf(vor) : this.children.length, 0, z); }};
for (const id of ["tag", "woche", "gleitzeit"]) liste.children.push({dataset: {kachel: id}, parentElement: liste, classList: {add() {}, remove() {}},
  get nextSibling() { return liste.children[liste.children.indexOf(this) + 1] || null; }, getBoundingClientRect() { const i = liste.children.indexOf(this); return {top: i * 52, bottom: i * 52 + 52}; }});
const griff = {...hoerer(HOERER.griff), closest: () => liste.children[0], setPointerCapture() {}};
const folge = () => liste.children.map(z => z.dataset.kachel);
"""


@MIT_NODE
class ZiehenAmGriff(unittest.TestCase):
    """D9, Nacharbeit: Nach dem Ziehen stimmt die Anzeige immer mit dem Gespeicherten; Escape bricht ab, Loslassen ohne Bewegung speichert nichts."""

    def ziehen(self, schritte: str) -> dict:
        """Startet uebersichtZiehen am Griff der ersten Zeile, führt schritte aus; Rückgabe: Aufrufe, Folge der Liste, übrige Hörer."""
        prog = "\n".join([ZIEH_ATTRAPPE, block(lesen("seiten/einstellungen_aussehen.js"), "function uebersichtZiehen("),
                          "uebersichtZiehen({preventDefault() {}, pointerId: 1}, griff);", schritte,
                          "console.log(JSON.stringify({...AUFRUFE, folge: folge(), hoerer: [...Object.keys(HOERER.griff), ...Object.keys(HOERER.dokument)]}));"])
        return node_json(prog)

    def test_loslassen_zeichnet_neu_auch_wenn_nicht_gespeichert(self):
        """Nach dem Loslassen mit geänderter Folge: speichern versucht, Karte neu gezeichnet (auch wenn nichts gespeichert wurde), keine Hörer übrig."""
        e = self.ziehen("HOERER.griff.pointermove({clientY: 120}); HOERER.griff.pointerup({type: 'pointerup'});")
        self.assertEqual(e["gesetzt"], [["woche", "gleitzeit", "tag"]])
        self.assertEqual(e["neu"], 1)
        self.assertEqual(e["hoerer"], [])

    def test_ohne_bewegung_nichts_gespeichert(self):
        """Loslassen ohne Bewegung speichert nichts."""
        e = self.ziehen("HOERER.griff.pointerup({type: 'pointerup'});")
        self.assertEqual(e["gesetzt"], [])
        self.assertEqual(e["hoerer"], [])

    def test_escape_bricht_ab(self):
        """Escape bricht ab: nichts gespeichert, Karte aus dem Gespeicherten neu gezeichnet, keine Hörer übrig."""
        e = self.ziehen("HOERER.griff.pointermove({clientY: 120}); HOERER.dokument.keydown({key: 'Escape', type: 'keydown'});")
        self.assertEqual(e["gesetzt"], [])
        self.assertEqual(e["neu"], 1)
        self.assertEqual(e["hoerer"], [])

    def test_andere_taste_zieht_weiter(self):
        """Eine andere Taste bricht nicht ab; die Folge nach dem Ziehen wird gespeichert."""
        e = self.ziehen("HOERER.dokument.keydown({key: 'a', type: 'keydown'}); HOERER.griff.pointermove({clientY: 60}); HOERER.griff.pointerup({type: 'pointerup'});")
        self.assertEqual(e["gesetzt"], [["woche", "tag", "gleitzeit"]])


class Dichte(unittest.TestCase):
    """D9: Zeilen der Liste 52 px hoch (Tippfläche 44 px bleibt), am Rechner Griff zum Ziehen, Pfeile nur bei Zeiger darüber oder Fokus (Tastatur), am Handy immer."""

    def test_zeile_52_px(self):
        """Zeilenhöhe 52 px als Token im :root-Block (Maße nur über Token)."""
        css = re.sub(r"\s+", "", lesen("seiten/einstellungen.css"))
        self.assertIn("body[data-design].anordnen>.zeile{min-height:var(--liste-zeile);", css)
        self.assertRegex(re.sub(r"\s+", "", lesen("grundlage.css")), r":root\{[^}]*--liste-zeile:52px;")

    def test_zeile_und_griff_ohne_literale(self):
        """Zeile und Griff der Liste nehmen ihre Maße nur aus Token, kein px-Wert in der Regel."""
        css = re.sub(r"\s+", "", lesen("seiten/einstellungen.css"))
        for kopf in ("body[data-design].anordnen>.zeile{", ".anordnen.griff{"):
            with self.subTest(regel=kopf):
                inhalt = css.split(kopf, 1)[1].split("}", 1)[0]
                self.assertNotRegex(inhalt, r"\d+px")

    def test_hilfe_erklaert_pfeile_und_ziehen(self):
        """Die Hilfe „Kann ich die Kacheln anpassen?“ sagt, wie man die Folge ändert: Pfeile, am Rechner auch Ziehen am Griff (höchstens 4 Sätze, test_hilfe)."""
        text = block(lesen("seiten/hilfe.js"), "  uebersicht_anordnen: {")
        self.assertIn("<li>Die Folge änderst du mit den Pfeilen, am Rechner auch durch Ziehen am Griff links.</li><li>Das gilt nur auf diesem Gerät.</li>", text)

    def test_griff_nur_am_rechner(self):
        css = re.sub(r"\s+", "", lesen("seiten/einstellungen.css"))
        self.assertIn("body[data-design=handy].anordnen.griff{display:none}", css)
        self.assertIn("body[data-design=web].anordnen>li:not(:hover,:focus-within).pfeile{opacity:0}", css)
        js = lesen("seiten/einstellungen_aussehen.js")
        self.assertIn('<span class="griff" data-ziehen="uebersichtZiehen" aria-hidden="true">', js)
        self.assertIn('data-kachel="${k.id}">${GRIFF}<span>', js)


if __name__ == "__main__":
    unittest.main()
