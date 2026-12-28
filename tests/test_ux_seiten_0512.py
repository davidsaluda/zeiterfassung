# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""UX-Prüfung vom 05.12.2026, Punkte 7, 8, 9, 10, 11 und 14: Erster Start ohne Warnungen und Salden, „Zu tun“ mit einem Hauptknopf je Eintrag und
ohne doppelte Quote-Ampel, Woche mit den Tagen vor der Grafik, Synchronisieren mit der Einrichtung zuerst und begründetem gesperrtem Knopf, Jahr mit
zusammengefassten Monaten vor Beginn der Erfassung, Export mit eindeutigen Knöpfen und einer Schreibweise für Wege."""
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
from test_bereiche import rechnen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
PRUEFEN = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")


def zustaende(datei: str) -> str:
    """Quelltext einer Datei zustaende/<datei> der Design-Prüfung."""
    with open(os.path.join(PRUEFEN, datei), encoding="utf-8") as f:
        return f.read()


def ohne_ampel(ausdruck: str):
    """Wert von ausdruck (JSON) mit ZUTUN_AMPEL und zutunOhneAmpel aus bausteine/bereiche.js in Node."""
    start = lesen("bausteine/bereiche.js")
    konst = next(z for z in start.splitlines() if z.startswith("const ZUTUN_AMPEL ="))
    prog = "\n".join([konst, block(start, "function zutunOhneAmpel("), f"console.log(JSON.stringify({ausdruck}) ?? 'null');"])
    return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


GELB = {"id": "urlaub-planen-2027", "stufe": "gelb", "text": "Urlaub 2027 planen.", "knopf": "Planen", "ziel": "#/urlaub"}
ROT = {"id": "attest-fehlt", "stufe": "rot", "text": "Attest fehlt.", "knopf": "Attest eintragen", "ziel": "#/krank"}
QUOTE_MONAT = {"id": "quote-monat", "stufe": "gelb", "text": "Homeoffice im Dezember droht über 80 %.", "knopf": "Ansehen", "ziel": "#/horest"}
QUOTE_JAHR = {"id": "quote-grenze", "stufe": "gelb", "text": "Prognose 2026 über 80 % Homeoffice.", "knopf": "Ansehen", "ziel": "#/jahr"}


class ErsterStartRuhig(unittest.TestCase):
    """Punkt 7: Solange die Karte „Erster Start“ offen ist, zeigt die Übersicht nur sie und die Karte Heute: keine Kacheln mit Saldo,
    keine Quote-Warnungen, kein „Zu tun“ und keine Zahl am Symbol (auch nicht auf anderen Seiten)."""

    def test_uebersicht_endet_nach_einrichtung_und_heute(self):
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        frueh = rumpf[rumpf.index("if (wahl)"):]
        frueh = frueh[:frueh.index("\n")]
        self.assertIn("return", frueh)
        self.assertIn("${heuteOben}", frueh)
        self.assertIn("const heuteOben = heuteKarte(", rumpf)
        self.assertNotIn("uebersichtReihe", frueh)
        self.assertLess(rumpf.index("if (wahl)"), rumpf.index("const teile = {"))   # vor den Kacheln, nicht nur ausgeblendet

    def test_zahl_am_symbol_ruht_waehrend_der_einrichtung(self):
        """Die Übersicht setzt die Zahl im Erststart selbst auf 0; einen Merker, den nur sie setzt, gibt es nicht mehr."""
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        frueh = rumpf[rumpf.index("if (wahl)"):]
        self.assertIn("zutunZahlSetzen(0)", frueh.splitlines()[0])
        for datei in ("seiten/start.js", "bausteine/bereiche.js", "anlauf.js", "grundlage.js"):
            self.assertNotIn("ZUTUN_RUHE", lesen(datei), datei)

    def test_andere_seiten_zaehlen_wie_die_uebersicht(self):
        """Anlauf, Rückkehr in die App und „Kacheln anpassen“ nutzen denselben Lader wie die Übersicht (Einrichtung, Ampel-Filter)."""
        self.assertIn("zutunZahlLaden()", block(lesen("grundlage.js"), "async function beimZurueckkommen("))
        self.assertIn("zutunZahlLaden()", lesen("anlauf.js"))
        aussehen = lesen("seiten/einstellungen_aussehen.js")
        self.assertNotIn("then(zutunZahl)", aussehen)
        self.assertEqual(aussehen.count("zutunZahlLaden()"), 2)

    def test_einrichtung_aus_derselben_quelle(self):
        """Ob die Einrichtung offen ist, sagt der Dienst (GET /api/einrichtung) für die Karte und für die Zahl gleich."""
        self.assertIn("einrichtungOffen()", block(lesen("seiten/start.js"), "async function einrichtungHtml("))
        self.assertIn("einrichtungOffen()", block(lesen("bausteine/bereiche.js"), "async function zutunZahlLaden("))


def zahl_laden(antworten: dict, vorab: str = "") -> list:
    """Führt zutunZahlLaden() mit den Bausteinen und quote_ampel.js in Node aus; antworten beantwortet api (Schlüssel Pfad, fehlt er: Fehler).
    Liefert [Zahl am Symbol oder 0, gefragte Pfade]."""
    from test_bereiche import BAUSTEINE, PLATZHALTER
    links = """const links = [0].map(() => ({attr: {}, kinder: [], setAttribute(k, v) { this.attr[k] = String(v); }, removeAttribute(k) { delete this.attr[k]; }, hasAttribute(k) { return k in this.attr; }, closest() { return null; },
      querySelector() { return this.kinder[0] || null; }, insertAdjacentHTML(o, h) { this.kinder = [{html: h, remove: () => { this.kinder = []; }}]; }}));
      document.querySelectorAll = () => links;"""
    api = f"""var PLATTFORM = "app", gefragt = [], ANTWORT = {json.dumps(antworten)};
      const mitGrenze = () => true, einOrt = () => "";
      var api = async (m, p) => {{ gefragt.push(p); if (ANTWORT[p] === undefined) throw new Error("x"); return ANTWORT[p]; }};"""
    prog = chr(10).join([PLATZHALTER, *(lesen(n) for n in BAUSTEINE), lesen("bausteine/quote_ampel.js"), links, api, vorab,
                      "(async () => { await zutunZahlLaden(); console.log(JSON.stringify([Number(links[0].kinder[0]?.html.match(/>([0-9]+)</)?.[1] || 0), gefragt])); })();"])
    return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class ZahlAmSymbolWieUebersicht(unittest.TestCase):
    """Nachprüfung 06.12.2026: Die Zahl am Symbol stimmt auf jeder Seite mit der Karte „Zu tun“ der Übersicht überein: ohne Quote-Hinweis, dessen
    Ampel dort warnt, und keine Zahl, solange die Einrichtung offen ist (auch nach einem Start direkt auf einer anderen Seite)."""

    ZUTUN = {"eintraege": [GELB, QUOTE_MONAT]}
    AMPEL = "/quote/ampel"

    def test_warnende_ampel_zaehlt_den_hinweis_nicht(self):
        zahl, gefragt = zahl_laden({"/zutun": self.ZUTUN, "/einrichtung": {"zeigen": False}, self.AMPEL: {"stufe": "gelb"}})
        self.assertEqual(zahl, 1)
        self.assertIn(self.AMPEL, gefragt)

    def test_gruene_ampel_zaehlt_den_hinweis(self):
        self.assertEqual(zahl_laden({"/zutun": self.ZUTUN, "/einrichtung": {"zeigen": False}, self.AMPEL: {"stufe": "gruen"}})[0], 2)

    def test_ausgeblendete_ampel_zaehlt_den_hinweis(self):
        aus = 'gespeichert.ho_uebersicht = JSON.stringify({folge: [], aus: ["quotekarte_monat"]});'   # Quote-Karte (Ampel und Ring) aus
        self.assertEqual(zahl_laden({"/zutun": self.ZUTUN, "/einrichtung": {"zeigen": False}, self.AMPEL: {"stufe": "rot"}}, aus)[0], 2)

    def test_ohne_quote_hinweis_keine_ampel_anfrage(self):
        zahl, gefragt = zahl_laden({"/zutun": {"eintraege": [GELB]}, "/einrichtung": {"zeigen": False}})
        self.assertEqual(zahl, 1)
        self.assertNotIn(self.AMPEL, gefragt)

    def test_einrichtung_offen_keine_zahl(self):
        self.assertEqual(zahl_laden({"/zutun": self.ZUTUN, "/einrichtung": {"zeigen": True}, self.AMPEL: {"stufe": "gruen"}})[0], 0)

    def test_einrichtung_unbekannt_zaehlt(self):
        """Antwortet der Dienst nicht zur Einrichtung, gilt sie als erledigt (wie die Karte, die dann fehlt)."""
        self.assertEqual(zahl_laden({"/zutun": {"eintraege": [GELB]}})[0], 1)

    def test_zustand_erster_start_ruhig(self):
        self.assertIn('"leer/start-erststart-ruhig"', zustaende("start.mjs"))


@MIT_NODE
class ZuTunKompakt(unittest.TestCase):
    """Punkt 8: je Eintrag ein Hauptknopf; „Später“ und „Nicht mehr zeigen“ liegen in einem kleinen Menü „Ausblenden“ (natives details, 44 px)."""

    def karte(self, eintraege):
        """HTML der Karte „Zu tun“ zu den Einträgen (Bausteine wie test_bereiche, dazu die Teile der Karte aus start.js)."""
        start = lesen("seiten/start.js")
        konst = [z for z in start.splitlines() if z.startswith(("const ZUTUN_ZIEL", "const ZUTUN_RELEASE", "const ZUTUN_TAG", "const ZUTUN_DRINGEND"))]
        konst += [z for z in lesen("grundlage.js").splitlines() if z.startswith(("const kl =", "const ZUTUN_"))]
        teile = [block(start, k) for k in ("function zutunStufe(", "function zutunTage(", "function zutunKnopf(", "function zutunMehr(", "function zutunMitVersion(", "function zutunErlaubnis(", "function zutunKarte(")]
        return rechnen(f"zutunKarte({json.dumps({'eintraege': eintraege})})", "\n".join([*konst, *teile]))

    def test_ein_hauptknopf_rest_im_menue(self):
        html = self.karte([GELB])
        knoepfe = html[html.index('<div class="knoepfe">'):]
        vor_menue = knoepfe[:knoepfe.index("<details")]
        self.assertNotIn("zutunSpaeter", vor_menue)
        self.assertNotIn("zutunAus", vor_menue)
        menue = knoepfe[knoepfe.index("<details"):knoepfe.index("</details>")]
        self.assertIn('class="zt-mehr"', menue)
        self.assertIn("<summary", menue)
        self.assertIn("zutunSpaeter", menue)
        self.assertIn("zutunAus", menue)

    def test_rot_ohne_nicht_mehr_zeigen(self):
        html = self.karte([ROT])
        self.assertIn("zutunSpaeter", html)
        self.assertNotIn("zutunAus", html)

    def test_menue_nennt_den_eintrag_fuer_den_screenreader(self):
        self.assertIn('aria-label="Ausblenden: Urlaub 2027 planen."', self.karte([GELB]))

    def test_stufe_sichtbar_nicht_nur_als_farbe(self):
        """D2: Rot und Gelb tragen ein sichtbares Etikett vor dem Text (Farbe nie allein); „Hinweis“ bleibt nur für den Screenreader."""
        info = dict(GELB, id="info", stufe="info")
        for eintrag, etikett in ((ROT, "Dringend"), (GELB, "Bald erledigen")):
            with self.subTest(eintrag["stufe"]):
                sichtbar = re.sub(r"<[^>]+>", "", re.sub(r'<span class="sr">.*?</span>', "", self.karte([eintrag])))
                self.assertIn(f"{etikett} {eintrag['text']}", sichtbar)
        html = self.karte([info])
        self.assertIn('<span class="sr">Hinweis: </span>', html)
        self.assertNotIn("zt-stufe", html)

    def test_erlaubniszeile_zaehlt_nicht_und_geht_mit_der_letzten_version(self):
        """Die Zeile „Erlaubnis fehlt“ hat kein data-zutun (zählt nicht am Symbol); Einträge mit Version tragen data-version, damit zutunWeg sie mit dem letzten entfernt."""
        konst = "globalThis.updateErlaubnisFehlt = () => true; globalThis.UPDATE_ERLAUBNIS_FEHLT = \"x\"; globalThis.wikiLink = () => \"\";"
        neu = dict(GELB, id="v", version="9", auto=True)
        html = self.karte_mit(konst, [GELB, neu])
        self.assertIn("update-erlaubnis", html)
        self.assertEqual(html.count("data-zutun="), 2)
        self.assertEqual(html.count("data-version"), 1)
        weg = block(lesen("seiten/start.js"), "function zutunWeg(")
        self.assertIn('li[data-zutun]', weg)
        self.assertIn('li[data-version]', weg)

    def karte_mit(self, vorspann, eintraege):
        """Wie karte, mit eigenem Vorspann (Stellvertreter für die Erlaubnis aus darstellung.js)."""
        start = lesen("seiten/start.js")
        konst = [z for z in start.splitlines() if z.startswith(("const ZUTUN_ZIEL", "const ZUTUN_RELEASE", "const ZUTUN_TAG", "const ZUTUN_DRINGEND", "const ZUTUN_VERSION"))]
        konst += [z for z in lesen("grundlage.js").splitlines() if z.startswith(("const kl =", "const ZUTUN_"))]
        teile = [block(start, k) for k in ("function zutunStufe(", "function zutunTage(", "function zutunKnopf(", "function zutunMehr(", "function zutunMitVersion(", "function zutunErlaubnis(", "function zutunKarte(")]
        return rechnen(f"zutunKarte({json.dumps({'eintraege': eintraege})})", "\n".join([vorspann, *konst, *teile]))

    def test_fokus_nach_dem_entfernen_auch_auf_das_menue(self):
        self.assertIn('querySelector("a, button, summary")', block(lesen("seiten/start.js"), "function zutunWeg("))


@MIT_NODE
class HilfeKenntDieNeueBedienung(unittest.TestCase):
    """Punkte 7 und 8: Die Hilfe beschreibt den ruhigen ersten Start und die Knöpfe je Eintrag in „Zu tun“."""

    def test_anfang_nennt_die_ruhige_uebersicht(self):
        """Bis die Einrichtung fertig ist, zeigt der Live-Stand nur sie, das Angebot der Demo und die Hauptkachel (höchstens vier Sätze je Abschnitt, test_hilfe)."""
        hilfe = lesen("seiten/hilfe.js")
        self.assertIn("Bis die Einrichtung fertig ist, zeigt der Live-Stand nur sie, das Angebot der Demo und die Hauptkachel", hilfe)
        self.assertNotIn("Sicherung; bis die Einrichtung", hilfe)                     # nicht mitten im Fall „anderes Gerät“

    def test_zutun_nennt_knopf_und_ausblenden(self):
        """Je Eintrag ein Knopf zum Ziel; „Später“ und „Nicht mehr zeigen“ liegen unter „Ausblenden“; die Quote-Warnung steht nur einmal."""
        hilfe = lesen("seiten/hilfe.js")
        self.assertIn("Je Eintrag führt ein Knopf zum Ziel", hilfe)                 # T12: dazwischen Monatsnachweis und Startwerte
        self.assertIn("Unter „Ausblenden“ blendet „Später“ einen Eintrag 7 Tage aus.", hilfe)
        self.assertIn("„Nicht mehr zeigen“ blendet ihn für immer aus", hilfe)
        self.assertIn("fehlt derselbe Hinweis hier", hilfe)


class WocheUndKontoErklaert(unittest.TestCase):
    """Wochensaldo vor dem Beginn des Gleitzeit-Kontos (Entscheidung des Entwicklers 15.12.2026, Variante A statt B vom 06.12.2026): die Woche
    zählt wie das Konto erst ab seinem Beginn; Hilfe und Doku sagen es (Rechnung: test_wochensaldo_beginn)."""
    SATZ = "Die Woche zählt Soll und Saldo wie das Gleitzeit-Konto erst ab seinem Beginn (Startwerte, sonst erster Eintrag, spätestens heute); Tage davor zählen nicht"
    HILFE = "Die Woche zählt Soll und Saldo wie das Gleitzeit-Konto erst ab seinem Beginn. Tage davor zählen nicht"   # Hilfe als Liste in kurzen Sätzen (Stilblatt 17.12.2026)

    def test_hilfe_beim_wochenziel(self):
        """Im Abschnitt Wochenziel, nur mit Gleitzeit-Konto; ein Satz, weil der Abschnitt höchstens vier Sätze hat (test_hilfe)."""
        wochenziel = next(z for z in lesen("seiten/hilfe.js").splitlines() if z.lstrip().startswith("wochenziel: {"))
        self.assertIn("[[gleitzeit]]<li>" + self.HILFE + ".</li><li>Der Beginn sind die Startwerte, sonst der erste Eintrag, spätestens heute.</li>[[/]]", wochenziel)

    def test_readme_und_weitergabe(self):
        for name in ("README.md", "WEITERGABE.md"):
            pfad = os.path.join(HIER, "..", name)
            if not os.path.isfile(pfad):                       # Weitergabe-Kopie: WEITERGABE.md steht dort als README.md
                continue
            with open(pfad, encoding="utf-8") as f:
                self.assertIn(self.SATZ + ".", f.read(), name)


class ZuTunOhneDoppelteAmpel(unittest.TestCase):
    """Punkt 8: Steht die Ampel-Kachel eines Zeitraums auf der Übersicht, fehlt der Quote-Hinweis desselben Zeitraums in „Zu tun“ (sonst dieselbe Lage
    einmal in Tagen und einmal in Stunden)."""

    def ohne(self, eintraege, ampeln):
        """Kennungen der Einträge, die nach zutunOhneAmpel bleiben (ampeln: Zeiträume mit sichtbarer Ampel-Kachel)."""
        return ohne_ampel(f"zutunOhneAmpel({{eintraege: {json.dumps(eintraege)}}}, {json.dumps(ampeln)}).eintraege.map(e => e.id)")

    def test_monat_und_jahr(self):
        alle = [GELB, QUOTE_MONAT, QUOTE_JAHR]
        self.assertEqual(self.ohne(alle, ["monat", "jahr"]), ["urlaub-planen-2027"])
        self.assertEqual(self.ohne(alle, ["monat"]), ["urlaub-planen-2027", "quote-grenze"])
        self.assertEqual(self.ohne(alle, []), ["urlaub-planen-2027", "quote-monat", "quote-grenze"])

    def test_ohne_antwort(self):
        self.assertIsNone(ohne_ampel("zutunOhneAmpel(null, ['monat'])"))

    def test_nur_warnende_ampeln(self):
        """Eine grüne Ampel sagt nichts zur Gefahr: dann bleibt der Hinweis in „Zu tun“. Ausgeblendete Ampel-Kacheln zählen nicht."""
        from test_ui_abwesenheit import node
        qa = {"stufe": "gruen", "jahr": {"stufe": "gelb"}}
        self.assertEqual(node("bausteine/bereiche.js", f"ampelnWarnend({json.dumps(qa)}, [])"), ["jahr"])
        self.assertEqual(node("bausteine/bereiche.js", f"ampelnWarnend({json.dumps({**qa, 'stufe': 'rot'})}, ['quotekarte_jahr'])"), ["monat"])
        self.assertEqual(node("bausteine/bereiche.js", "ampelnWarnend(null, [])"), [])

    def test_uebersicht_zaehlt_dieselben(self):
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertIn("zutunZahl(ztSicht)", rumpf)
        self.assertIn("zutunTeilen(ztSicht)", rumpf)


class WocheTageZuerst(unittest.TestCase):
    """Punkt 9: Auf der Woche stehen die 7 Tage vor dem Gleitzeit-Verlauf; die Tage sucht und tippt man, die Grafik ist Zusatz."""

    def test_tage_vor_verlauf(self):
        rumpf = block(lesen("seiten/woche.js"), "async function seiteWoche(")
        ausgabe = rumpf[rumpf.index("return `"):]
        self.assertLess(ausgabe.index("${zeilen}"), ausgabe.index("${verlauf}"))

    def test_zustand(self):
        self.assertIn('"woche/tage-vor-verlauf"', zustaende("woche.mjs"))


def monat(nr: int, vor: bool) -> dict:
    """Ein Monat der Antwort von GET /api/jahr (Werte 0), vor oder ab Beginn der Erfassung."""
    namen = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
    summe = {"quote": 0.5, "ho_tage": 0, "dst_tage": 0, "urlaub": 0, "soll_tage": 0}
    text = {"quote": "50,00 %", "ho": "00:00", "dst": "00:00", "ist": "00:00"}
    return {"monat": nr, "name": namen[nr - 1], "summe": summe, "text": text, "rot": False, "vor_beginn": vor}


@MIT_NODE
class JahrVorBeginnZusammen(unittest.TestCase):
    """Punkt 11: Die Monate vor Beginn der Erfassung stehen als eine Zeile „Jan–Aug: vor Beginn der Erfassung“ (nicht antippbar) und
    fehlen in den Säulen; die übrigen Säulen werden dadurch breiter."""

    MONATE = [monat(n, n <= 8) for n in range(1, 13)]

    def jahr(self, ausdruck):
        """Wert von ausdruck mit jahr.js in Node (Helfer wie test_ui_abwesenheit)."""
        from test_ui_abwesenheit import node
        return node("seiten/jahr.js", ausdruck)

    def test_eine_zeile_fuer_alle_monate_davor(self):
        html = self.jahr(f"jahrMonatsZeilen({json.dumps(self.MONATE)}, (name, s, t, rot, m) => `<tr data-m=\"${{m}}\"><td>${{name}}</td></tr>`)")
        self.assertEqual(html.count("vor-beginn"), 1)
        self.assertIn("Jan–Aug: vor Beginn der Erfassung", html)
        self.assertEqual(html.count("data-m="), 4)                       # September bis Dezember je eine Zeile
        self.assertNotIn("monatOeffnen", html.split("</tr>")[0])          # die Sammelzeile öffnet keinen Monat

    def test_ein_monat_davor_ohne_spanne(self):
        monate = [monat(n, n == 1) for n in range(1, 13)]
        html = self.jahr(f"jahrMonatsZeilen({json.dumps(monate)}, () => '')")
        self.assertIn("Jan: vor Beginn der Erfassung", html)

    def test_ohne_monate_davor_keine_sammelzeile(self):
        monate = [monat(n, False) for n in range(1, 13)]
        self.assertNotIn("vor-beginn", self.jahr(f"jahrMonatsZeilen({json.dumps(monate)}, () => '')"))

    def test_saeulen_ohne_monate_davor(self):
        html = self.jahr(f"jahrBalken({{monate: {json.dumps(self.MONATE)}}})")
        self.assertEqual(html.count("<a "), 4)
        self.assertIn('href="#/monat/2026/9"', html)

    def test_alle_vor_beginn_zeigt_trotzdem_saeulen(self):
        """Ein Jahr ganz vor Beginn: die Säulen bleiben (grau), sonst stünde eine leere Fläche da."""
        monate = [monat(n, True) for n in range(1, 13)]
        self.assertEqual(self.jahr(f"jahrBalken({{monate: {json.dumps(monate)}}})").count("<a "), 12)

    def test_zustand(self):
        self.assertIn('"jahr/vor-beginn-zusammen"', zustaende("jahr.mjs"))

    def test_saeulen_ohne_luecke_tippflaeche_volle_spalte(self):
        """Auch im vollen Jahr (12 Säulen) zählt die ganze Spaltenbreite als Tippfläche: kein gap, der Abstand liegt als padding im Link."""
        css = lesen("seiten/jahr.css")
        self.assertRegex(css, r"\.balken\{[^}]*gap:0[;}]")
        self.assertRegex(css, r"\.balken a\{[^}]*padding:0 3px")

    def test_zustand_volles_jahr(self):
        """Design-Zustand mit 12 Säulen, der mindestens 24 px je Säule misst (WCAG 2.5.8)."""
        quelle = zustaende("jahr.mjs")
        self.assertIn('"jahr/volles-jahr-saeulen"', quelle)
        self.assertIn("< 24", quelle)


class ExportKlar(unittest.TestCase):
    """Punkt 14: Knöpfe „Aktueller Monat“ und „Aktuelles Jahr“ statt zweimal „Heute“; der Monatsnachweis steht im selben Bereich wie der Export,
    darum „im Reiter Monatsnachweis“ statt des Menüwegs; Wege überall mit derselben Schreibweise (weg, WEG_TRENNER „ → “)."""

    @MIT_NODE
    def test_knopf_nennt_den_zeitraum(self):
        from test_ui_abwesenheit import node
        html = node("seiten/export.js", "auswahlHeute('ex-monat', 'Monat', [['2026-12', 'Dezember 2026']], '2026-12', 'w', 'data-klick=\"h\"', 'aktueller Monat')")
        self.assertIn(">Aktueller Monat</button>", html)
        self.assertNotIn(">Heute", html)

    @MIT_NODE
    def test_verweis_im_selben_bereich_als_reiter(self):
        self.assertEqual(rechnen('wegLink("export", "monatsnachweis")'), 'im Reiter <a href="#/monatsnachweis">Monatsnachweis</a>')
        self.assertEqual(rechnen('wegLink("start", "monatsnachweis")'), 'unter <a href="#/monatsnachweis">Auswertung → Monatsnachweis</a>')

    @MIT_NODE
    def test_verweis_auf_unbekannte_seite_stuerzt_nicht_ab(self):
        """Ziel in keinem Bereich (bereichVon fällt auf den ersten zurück): kein TypeError, der Text nennt den Weg wie weg()."""
        self.assertEqual(rechnen('wegLink("start", "gibtsnicht")'), 'im Reiter <a href="#/gibtsnicht">Live-Stand</a>')
        self.assertEqual(rechnen('wegLink("export", "gibtsnicht")'), 'unter <a href="#/gibtsnicht">Live-Stand</a>')

    def test_export_nutzt_den_verweis(self):
        self.assertIn('wegLink("export", "monatsnachweis")', block(lesen("seiten/export.js"), "function teilenKarte("))

    def test_eine_schreibweise_fuer_wege(self):
        """Sichtbare Texte trennen die Teile eines Wegs nur mit „ → “ (WEG_TRENNER); „ › “ steht nur in Kommentaren und an Pfeil-Knöpfen."""
        import re
        from webtext import ohne_kommentare
        self.assertIn('const WEG_TRENNER = " → ";', lesen("bausteine/bereiche.js"))
        weg_mit_winkel = re.compile(r"[A-Za-zäöüÄÖÜ] › [A-ZÄÖÜ]")
        self.assertEqual(weg_mit_winkel.findall(ohne_kommentare(lesen("app.js"))), [])
        app = os.path.join(HIER, "..", "app")
        for ordner in ("daten", "kern", "routen"):
            for name in os.listdir(os.path.join(app, ordner)):
                if name.endswith(".py"):
                    with open(os.path.join(app, ordner, name), encoding="utf-8") as f:
                        zeilen = [z for z in f if not z.lstrip().startswith("#") and '"""' not in z]
                    self.assertEqual(weg_mit_winkel.findall("".join(zeilen)), [], name)

    def test_zustand(self):
        self.assertIn('"export/klar"', zustaende("export.mjs"))


def sperr_grund(stand: dict, felder: bool = True, ort_karte: bool = True) -> str:
    """Ergebnis von syncSperrGrund(stand, felder, ortKarte) aus darstellung.js in Node (mit syncEingerichtet aus der Grundlage, weg als Platzhalter)."""
    darstellung, grundlage = lesen("darstellung.js"), lesen("grundlage.js")
    konst = [z for z in darstellung.splitlines() if z.startswith("const SYNC_GRUND")]
    prog = "\n".join(["const weg = s => 'Daten → Sicherung';", *konst, block(grundlage, "function syncEingerichtet("), block(darstellung, "function syncSperrGrund("),
                      f"console.log(JSON.stringify(syncSperrGrund({json.dumps(stand)}, {json.dumps(felder)}, {json.dumps(ort_karte)})));"])
    return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class SyncEinrichtungZuerst(unittest.TestCase):
    """Punkt 10: Ist der Sync nicht bereit, steht die Einrichtung (Passwort) vor der Geräteliste, und „Jetzt synchronisieren“ nennt sichtbar,
    warum es gesperrt ist (aria-describedby). Verschlüsselung, Anmeldung und Format bleiben unverändert."""

    def test_grund_ohne_speicherort(self):
        """Ohne Speicherort: Verweis auf die Karten darüber (sie stehen dann vor der Hauptkarte), ohne technischen Klammerzusatz."""
        self.assertEqual(sperr_grund({"ziel": {"eingerichtet": False}, "passwort": False}), "Erst oben einen Speicherort einrichten.")

    def test_grund_ohne_speicherort_ohne_karte(self):
        """Web-App mit abgeschaltetem Modul GitHub: es gibt keine Karte eines Speicherorts, der Grund nennt das Modul."""
        grund = sperr_grund({"ziel": {"eingerichtet": False}, "passwort": False}, False, False)
        self.assertIn("GitHub", grund)
        self.assertNotIn("oben", grund)

    def test_grund_ohne_passwort(self):
        self.assertIn("Passwort festlegen", sperr_grund({"server": "x", "passwort": False}))

    def test_grund_ohne_felder_wiederholt_den_hinweis_nicht(self):
        """Web-App und Android: der Weg zur Sicherung steht schon im Hinweis darüber, der Grund verweist nur kurz darauf."""
        self.assertEqual(sperr_grund({"github": {"repo": "a/b"}, "passwort": False}, False), "Erst das oben genannte Passwort festlegen.")

    def test_grund_fern_anschluss(self):
        self.assertIn("an dem Gerät selbst", sperr_grund({"fern": True, "server": "x", "passwort": False}))

    def test_bereit_ohne_grund(self):
        self.assertEqual(sperr_grund({"server": "x", "passwort": True}), "")

    def test_knopf_verweist_auf_den_grund(self):
        js = lesen("darstellung.js")
        karte = block(js, "async function syncKarte(")
        self.assertIn('aria-describedby="sync-grund"', next(z for z in js.splitlines() if z.startswith("const syncJetztKnopf")))   # U10: ein Knopf für Status und Karte
        self.assertIn('id="sync-grund"', karte)

    def test_geraete_nach_der_einrichtung_wenn_nicht_bereit(self):
        karte = block(lesen("darstellung.js"), "async function syncKarte(")
        self.assertIn("${bereit && !fern ? syncGesundheitHtml(s.andere_geraete || []) + geraete : \"\"}", karte)   # Stand der Geräte (16.12.2026) davor
        self.assertIn("${bereit ? \"\" : geraete}", karte)
        self.assertLess(karte.index("${bereit && !fern ? syncGesundheitHtml"), karte.index("syncJetztKnopf(bereit)}"))       # U10: der Knopf kommt aus syncJetztKnopf
        self.assertLess(karte.index("syncJetztKnopf(bereit)}"), karte.index("${bereit ? \"\" : geraete}"))

    def test_speicherorte_vor_der_hauptkarte_ohne_einrichtung(self):
        """Ohne Speicherort stehen die Karten Cloud-Ordner, Server, Im selben Netz und GitHub vor der Hauptkarte, eingerichtet darunter
        (seit U10 die eingerichteten gleich unter der Hauptkarte, die übrigen im Aufklapper); Konflikte und Koppeln bleiben unter der Hauptkarte."""
        js = lesen("darstellung.js")
        karte = block(js, "async function syncKarte(")
        html = karte[karte.index('$("#sync-karte").innerHTML'):]
        haupt = html.index("Mit anderen Geräten synchronisieren")
        self.assertLess(html.index("${vorn ? aktiv + andere : \"\"}"), haupt)
        self.assertLess(haupt, html.index("${vorn ? \"\" : aktiv}"))
        self.assertLess(haupt, html.index("syncKonflikteKarte(s)"))
        self.assertLess(haupt, html.index("syncKoppelnKarte(s)"))
        orte = block(js, "function syncOrte(")
        for k in ("syncOrdnerKarte(s)", "syncServerKarte(s)", "syncNetzKarte(s, desktop)", "syncGithubKarte(s)"):
            self.assertIn(k, orte)
            self.assertEqual(html.count(k), 0, k)
        self.assertIn("vorn = !syncEingerichtet(s)", karte)

    def test_zustand(self):
        self.assertIn('"sync/gesperrt-grund"', zustaende("sync.mjs"))
        self.assertIn('"leer/sync-speicherorte-zuerst"', zustaende("sync.mjs"))


if __name__ == "__main__":
    unittest.main()
