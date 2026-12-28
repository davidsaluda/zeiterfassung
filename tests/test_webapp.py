# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Web-App am iPhone wie eine App: Home-Bildschirm (Manifest, Symbole), Startbild, Start ohne Verbindung (Dienst-Skript sw.js),
klare Anzeige ohne Verbindung. Dazu die eigenständige Web-App ohne Server (web_bauen.py, mobil/web)."""
import glob
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from datetime import date, datetime, time
from unittest import mock
import urllib.request
import zipfile
import io

import server
import buendel
from daten import sicherung
from daten.profil_buero_homeoffice import NAME as BUERO_HOMEOFFICE                # Name des mitgelieferten Voreinstellungs-Profils (steht nur dort)

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, ".."))
from werkzeuge.bauen import web_bauen  # noqa: E402
sys.path.insert(0, HIER)                                                      # tests/webtext.py (bei „-m unittest tests.test_webapp“ nicht von selbst auf dem Pfad)
from webtext import WEB, block, lesen, ohne_kommentare, roh, skripte, stile  # noqa: E402
from tests import apptext  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.testhilfen import WANDUHR_OHNE_VERSATZ  # noqa: E402


def alle_skripte() -> str:
    """Alle Skripte der Oberfläche als ein Text."""
    return "\n".join(lesen(n) for n in skripte())


def js_auszug(js: str, name: str) -> str:
    """Quelltext einer Funktion oder einzeiligen Konstante aus app.js, zum Ausführen mit node."""
    for kopf in (f"\nfunction {name}(", f"\nasync function {name}("):
        if kopf in js:
            a = js.index(kopf) + 1
            return js[a:js.index("\n}\n", a) + 2]
    a = js.index(f"\nconst {name} = ") + 1
    return js[a:js.index("\n", a)]


def design_pruefung() -> str:
    """Quelltext der Design-Prüfung: pruef_design.mjs und die Zustände je Seite aus zustaende/*.mjs (falls es den Ordner gibt), hintereinander.
    Die Prüfungen fragen nach Zuständen und Klick-Skripten, gleich in welcher der Dateien sie stehen."""
    wurzel = os.path.join(HIER, "..")
    zustaende = sorted(glob.glob(os.path.join(wurzel, "werkzeuge", "pruefen", "zustaende", "*.mjs")))
    return "\n".join(lesen(name, wurzel) for name in ["werkzeuge/pruefen/pruef_design.mjs", *zustaende])


JS_GRUND = ("esc", "kl", "komma", "anzahl", "tage", "aufzaehlung", "PROGNOSE_OHNE_WERT", "PROGNOSE_OHNE_TEMPO", "AUTO_OHNE_TEMPO", "tempoQuote", "endeOffen", "endeQuote", "quoteFarbe", "prognoseKlasse")                  # Helfer, die die geprüften Anzeige-Funktionen brauchen
SPIELRAUM_TEILE = ("hilfe", "tageText", "ring", "hoModus", "mitGrenze", "einOrt", "quoteKopfHtml", "restKarte")   # Karte des HO-Spielraums mit Quote-Kopf


def js_ausfuehren(namen, vorab: str, aufruf: str):
    """Führt die genannten Teile von app.js mit node aus (vorab: Platzhalter wie KONFIG) und liefert das Ergebnis von aufruf."""
    js = lesen("app.js")
    prog = "\n".join([vorab, *(js_auszug(js, n) for n in (*JS_GRUND, *namen)), f"console.log(JSON.stringify({aufruf}));"])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def png_groesse(name: str) -> tuple:
    """Liefert Breite und Höhe eines PNG-Bildes aus seinem Kopf."""
    kopf = roh(name)[:24]
    assert kopf[:8] == b"\x89PNG\r\n\x1a\n", name
    return struct.unpack(">II", kopf[16:24])


class HomeBildschirm(unittest.TestCase):
    """Prüft die Installation auf dem Home-Bildschirm: Manifest, Startbilder und Anmeldung als App."""
    def test_manifest_fuer_die_installation(self):
        m = json.loads(lesen("manifest.webmanifest"))
        self.assertEqual((m["display"], m["start_url"], m["scope"], m["id"], m["lang"]), ("standalone", "./", "./", "./", "de"))
        groessen = {(i["sizes"], i.get("purpose", "any")) for i in m["icons"]}
        self.assertTrue({("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= groessen)
        for symbol in m["icons"]:
            if symbol["src"].endswith(".png"):
                breite = int(symbol["sizes"].split("x")[0])
                self.assertEqual(png_groesse(symbol["src"]), (breite, breite), symbol["src"])

    def test_startbilder_passen_zu_den_iphones(self):
        """iOS zeigt beim Start vom Home-Bildschirm nur ein Bild, das genau so groß ist wie der Bildschirm; sonst bleibt der Bildschirm weiß."""
        html = lesen("index.html")
        bilder = re.findall(r'<link rel="apple-touch-startup-image" media="([^"]+)" href="([^"]+)">', html)
        self.assertGreaterEqual(len(bilder), 20)
        gesehen = set()
        for media, datei in bilder:
            b, h, faktor = (int(x) for x in re.search(r"device-width: (\d+)px\) and \(device-height: (\d+)px\) and \(-webkit-device-pixel-ratio: (\d)\)", media).groups())
            self.assertEqual(png_groesse(datei), (b * faktor, h * faktor), datei)
            self.assertIn("(orientation: portrait)", media)
            gesehen.add((b, h, "dark" in media))
        for geraet in ((375, 667), (390, 844), (393, 852), (430, 932), (402, 874), (440, 956)):
            self.assertIn((*geraet, False), gesehen)
            self.assertIn((*geraet, True), gesehen)             # auch für das dunkle Design: kein weißer Blitz beim Start

    def test_seite_meldet_sich_als_app(self):
        html = lesen("index.html")
        for zeile in ('<meta name="apple-mobile-web-app-capable" content="yes">', '<meta name="mobile-web-app-capable" content="yes">',
                      '<link rel="apple-touch-icon" href="icon-180.png">', '<link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">', "viewport-fit=cover"):
            self.assertIn(zeile, html)


class PlusTasteBuchtAus(unittest.TestCase):
    """Wunsch 18.11.2026: Läuft die Stempeluhr, zeigt die Plus-Taste am Handy ein anderes Symbol und bucht mit einem Tipp aus
    (Ende jetzt, Pause nach Regel), mit Meldung. Geht das nicht (vergessen seit einem früheren Tag, über 10 Stunden), öffnet sie das Blatt mit dem Fehler."""
    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def stueck(self, kopf):
        """Liefert den Abschnitt von app.js ab dem Kopf bis zum Ende der Funktion."""
        f = self.js[self.js.index(kopf):]
        return f[:f.index("\n}\n")]

    def test_symbol_und_beschriftung_folgen_der_uhr(self):
        """Symbole stehen für Kommen (Pfeil hinein) und Gehen (Pfeil hinaus), nicht mehr für Plus."""
        a = self.stueck("function stempelAnzeige(")
        self.assertIn("FAB_GEHEN", a)
        self.assertIn("FAB_KOMMEN", a)
        self.assertIn("stempelTasteName()", a)                           # Name der Taste, auch für den Hauptknopf mit nur einem Ort
        name = self.js[self.js.index("const stempelTasteName "):].split("\n", 1)[0]
        self.assertIn("gehenSofortName()", name)                         # „Gehen jetzt buchen, 12:00“ (UX-Prüfung 05.12.2026)
        self.assertIn('"Kommen buchen"', name)

    def test_kacheln_folgen_der_uhr_sofort(self):
        """Ist Tag und Diese Woche der Übersicht zählen die laufende Uhr gleich mit, nicht erst beim nächsten Sekundentakt
        (Design-Prüfung 19.11.2026: Bild zeigte je nach Zeitpunkt 16:24 oder 17:24)."""
        self.assertIn("gleitzeitLaufend()", self.stueck("function stempelAnzeige("))

    def test_kommen_mit_zwei_knoepfen(self):
        """Wunsch 18.11.2026: Kommen ohne Eingabe, nur Ort wählen (Homeoffice oder Büro), Beginn jetzt; bei nur einem Ort sofort."""
        self.assertIn("schnellKommen()", self.stueck("function plusTaste("))
        k = self.stueck("function schnellKommen(")
        self.assertIn("einOrt()", k)
        self.assertIn("kommenMit(", k)
        self.assertIn("stempelBlatt()", k)                                 # „Mehr“: Beginn ändern oder nachtragen
        m = self.stueck("async function kommenMit(")
        self.assertIn('aktion: "start"', m)
        self.assertIn("beginn: erneutZeit(tipp) || jetztZeit()", m)   # Zeit des Tipps, nach Mitternacht jetzt (Bedienung 16.12.2026)
        self.assertIn("meldungOben(", m)

    def test_ein_tipp_bucht_aus(self):
        self.assertIn('$("#fab").onclick = gesperrt(plusTaste);', self.js)
        p = self.stueck("function plusTaste(")
        self.assertIn("schnellGehen()", p)
        g = self.stueck("async function schnellGehen(")
        self.assertIn('aktion: "stop"', g)
        self.assertIn("ende: jetztZeit()", g)
        self.assertIn("pause: null", g)
        self.assertIn("stempelFrueher()", g)                               # vergessen: nicht einfach jetzt buchen
        self.assertIn("stempelBlatt(", g)                                  # Fehler: Blatt mit Meldung
        self.assertIn("meldungOben(", g)


class KurzbefehleAmAppSymbol(unittest.TestCase):
    """Auswahl 19.11.2026: Die Android-Hülle ruft nach dem Laden kurzbefehl("kommen_ho" | "kommen_dst" | "gehen") auf.
    Die Oberfläche bucht auf denselben Wegen wie die mittlere Taste und nie etwas, das nicht zur Lage passt (dann öffnet das Blatt der Stempeluhr)."""
    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def lauf(self, kennung, laeuft=False, ort="", stempel_an=True, konfig_fehlt=False, pause=False, nachtragen=False, wache=None):
        """Führt kurzbefehl(kennung) mit node aus; alle Aufrufe nach außen sind Attrappen. Rückgabe: Liste der Aufrufe in Reihenfolge.
        wache: None = kein Blatt mit ungespeicherten Eingaben offen, sonst die Antwort der Rückfrage „Änderungen verwerfen?“ (True = verwerfen)."""
        attrappen = f"""
const log = [];
let blattWache = {json.dumps(None if wache is None else True)};
const eingabenVerwerfenFrage = async () => {{ log.push(["frage"]); return {json.dumps(bool(wache))}; }};
let KONFIG = {{}}, stempelDaten = null;
const api = async (m, pfad) => {{ log.push(["api", m, pfad]); if ({json.dumps(konfig_fehlt)}) throw new Error("weg");
  return {{werte: {{module_aus: {json.dumps([] if stempel_an else ["stempel"])}}}}}; }};
const modulAn = n => !(KONFIG.module_aus || []).includes(n);
const einOrt = () => {json.dumps(ort)};
const stempelLaden = async () => {{ log.push(["stempelLaden"]); stempelDaten = {{laeuft: {json.dumps(laeuft)}, art: "ho"}}; }};
const kommenMit = async art => log.push(["kommenMit", art]);
const schnellGehen = async () => log.push(["schnellGehen"]);
const stempelBlatt = async () => log.push(["stempelBlatt"]);
const pauseMachen = async () => log.push(["pauseMachen"]);
const weiterMachen = async () => log.push(["weiterMachen"]);
const pauseHeute = () => {json.dumps(pause)}, gehenNachtragen = () => {json.dumps(nachtragen)};
const meldungOben = t => log.push(["meldungOben", t]);
const weg = (s, u) => "Einstellungen → Module und Profile";"""
        prog = "\n".join([attrappen, js_auszug(self.js, "KURZBEFEHL_ORT"), js_auszug(self.js, "KURZBEFEHL_AKTIONEN"), js_auszug(self.js, "STEMPEL_AUS"), js_auszug(self.js, "kurzbefehl"),
                          f"kurzbefehl({json.dumps(kennung)}).then(() => console.log(JSON.stringify(log)));"])
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_kommen_bucht_den_genannten_ort(self):
        for kennung, art in (("kommen_ho", "ho"), ("kommen_dst", "dst")):
            self.assertEqual(self.lauf(kennung)[-1], ["kommenMit", art])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_pause_und_weiter_nur_wenn_die_lage_passt(self):
        """Widget, Benachrichtigung und App-Symbol (Bedienung 16.12.2026): Pause nur bei laufender Uhr (nicht bei vergessenem Gehen), Weiter nur in einer
        Pause von heute; sonst öffnet sich das Blatt, gebucht wird nichts."""
        self.assertEqual(self.lauf("pause", laeuft=True)[-1], ["pauseMachen"])
        self.assertEqual(self.lauf("pause")[-1], ["stempelBlatt"])
        self.assertEqual(self.lauf("pause", laeuft=True, nachtragen=True)[-1], ["stempelBlatt"])
        self.assertEqual(self.lauf("weiter", pause=True)[-1], ["weiterMachen"])
        self.assertEqual(self.lauf("weiter")[-1], ["stempelBlatt"])
        self.assertEqual(self.lauf("weiter", laeuft=True)[-1], ["stempelBlatt"])
        self.assertEqual(self.lauf("pause", laeuft=True, stempel_an=False)[-1][0], "meldungOben")

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_offenes_blatt_mit_eingaben_fragt_vor_dem_buchen(self):
        """Durchgang 12 Android: Bei einem Blatt mit ungespeicherten Eingaben fragt der Kurzbefehl zuerst; nein heißt: nichts geschieht, ja: gebucht wie sonst."""
        self.assertEqual(self.lauf("kommen_ho", wache=False), [["api", "GET", "/konfig"], ["frage"]])
        self.assertEqual(self.lauf("kommen_ho", wache=True)[-1], ["kommenMit", "ho"])
        self.assertNotIn(["frage"], self.lauf("kommen_ho"))                    # ohne Eingaben keine Frage

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_erst_regeln_und_uhr_holen(self):
        """Der Aufruf kommt gleich nach dem Laden der Seite: Regeln und Stand der Uhr können noch fehlen."""
        log = self.lauf("gehen", laeuft=True)
        self.assertEqual(log, [["api", "GET", "/konfig"], ["stempelLaden"], ["schnellGehen"]])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_regeln_nicht_erreichbar_bucht_trotzdem(self):
        self.assertEqual(self.lauf("kommen_ho", konfig_fehlt=True)[-1], ["kommenMit", "ho"])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_unpassende_lage_oeffnet_das_blatt(self):
        """Gehen ohne laufende Uhr, Kommen bei laufender Uhr, Kommen an einem Ort, den das Profil nicht kennt: nichts buchen, Blatt zeigen."""
        self.assertEqual(self.lauf("gehen", laeuft=False)[-1], ["stempelBlatt"])
        self.assertEqual(self.lauf("kommen_dst", laeuft=True)[-1], ["stempelBlatt"])
        self.assertEqual(self.lauf("kommen_ho", ort="dst")[-1], ["stempelBlatt"])
        self.assertEqual(self.lauf("kommen_dst", ort="dst")[-1], ["kommenMit", "dst"])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_stempeluhr_aus_meldet_sich(self):
        log = self.lauf("kommen_ho", stempel_an=False)
        self.assertEqual(log[-1][0], "meldungOben")
        self.assertNotIn(["stempelLaden"], log)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_unbekannte_kennung_tut_nichts(self):
        for kennung in ("", "constructor", "toString", "__proto__", "kommen", "GEHEN"):
            self.assertEqual(self.lauf(kennung), [], kennung)


class WiederhergestelltMeldung(unittest.TestCase):
    """Fund 09.12.2026: Die Meldung nach dem Wiederherstellen nennt eine dabei beendete Stempeluhr (uhr_beendet), sonst ginge die Zeit still verloren."""
    NAMEN = ("zeitpunktText", "uhrBeendetText", "wiederhergestelltText")
    VORAB = 'const zeitHeuteIso = () => "2026-12-09";'

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_heute_nur_die_uhrzeit(self):
        text = js_ausfuehren(self.NAMEN, self.VORAB, 'wiederhergestelltText({tage: 12, uhr_beendet: "2026-12-09T08:15:00"})')
        self.assertIn("Wiederhergestellt: 12 Tage. Die laufende Stempeluhr (seit 08:15 Uhr) ist beendet. Bitte die Zeit seit dem Kommen nachtragen.", text)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_anderer_tag_mit_datum(self):
        text = js_ausfuehren(self.NAMEN, self.VORAB, 'wiederhergestelltText({tage: 1, uhr_beendet: "2026-12-08T22:40:00"})')
        self.assertIn("(seit 08.12.2026, 22:40)", text)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_ohne_uhr_kein_satz(self):
        for r in ('{tage: 3, uhr_beendet: ""}', "{tage: 3}"):
            text = js_ausfuehren(self.NAMEN, self.VORAB, f"wiederhergestelltText({r})")
            self.assertEqual(text, "Wiederhergestellt: 3 Tage. Der Stand davor ist gesichert. Du kannst ihn unter „Wiederherstellen“ herunterladen.")


class FeierabendZeile(unittest.TestCase):
    """Gate 26.11.2026: Die Zeile im Band der laufenden Uhr bricht nur am „·“ um, nie in „10-Stunden-Grenze um 18:30“ (große Schrift, 375 px);
    auch nach dem Wechsel von „um“ auf „seit“ bleibt jeder Teil am Stück."""

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_teile_am_stueck_auch_nach_seit(self):
        vorab = """const KONFIG = {}; let stempelDaten = {laeuft: true, start: "2026-11-18T08:00:00", soll_erreicht_um: "2026-11-18T16:30:00", grenze_10h_um: "2026-11-18T18:30:00"};
let sek = 3600; const stempelSekunden = () => sek;
const el = {textContent: "", set innerHTML(h) { this.html = h; this.textContent = h.replace(/<[^>]+>/g, ""); }};
const $ = s => s === "#b-ziel" ? el : null;"""
        namen = ("ZAHL_VOR_PROZENT", "ZAHL_VOR_EINHEIT", "WERTPAAR", "SPANNE", "ORDNUNGSZAHL", "STUNDEN_GRENZE", "festText",   # festText seit 09.12.2026 (Band und Kachel)
                 "KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "ZEHN_STUNDEN_MIN", "freigabeGrenze", "grenzeName", "feierabendGrenze",       # Name der Grenze (R3, 29.11.2026)
                 "FEIERABEND_SOLL", "feierabendTeil", "feierabendTeile", "feierabendText", "feierabendHtml", "grenzeKachelHtml", "feierabendLaufend")
        stueck, GRENZE_FEST = '<span class="am-stueck">', "10‑Stunden‑Grenze"   # festText: Wortverbinder ohne Umbruch
        self.assertEqual(js_ausfuehren(namen, vorab, "feierabendHtml()"),
                         f"{stueck}Soll erreicht um 16:30</span> · {stueck}{GRENZE_FEST} um 18:30</span>")
        html = js_ausfuehren(namen, vorab, "(sek = 9 * 3600, feierabendLaufend(), el.html)")
        self.assertEqual(html, f"{stueck}Soll erreicht seit 16:30</span> · {stueck}{GRENZE_FEST} um 18:30</span>")


class GehenVergessen(unittest.TestCase):
    """Wunsch 22.11.2026: Läuft die Stempeluhr seit einem früheren Tag oder seit über 10 Stunden, fragt die App beim Öffnen und beim Zurückkehren
    einmal in einem eigenen Blatt nach der echten Gehen-Zeit. Nicht in der Demo, nicht in der Einrichtung, nicht über einem anderen Blatt, nach „Später“
    in dieser Sitzung nicht wieder. Gebucht wird über dieselbe Route wie „Gehen“ im Blatt der Stempeluhr."""
    JETZT_MS = 1_800_000_000_000                                        # fester Zeitpunkt für Date.now(), sonst wäre „genau 10 Stunden“ nach Millisekunden schon darüber

    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def lauf(self, aufruf, daten=None, demo=False, blatt_offen=False, einrichtung=False, spaeter="", stempel_an=True, ziel=""):
        """Führt aufruf mit node aus (Funktionen aus stempeluhr.js und darstellung.js, Seite und Dienst als Attrappen). Rückgabe: {log, wert}."""
        attrappen = f"""
const log = [], EIGEN = "";
Date.now = () => {self.JETZT_MS};
const heute = new Date();
let KONFIG = {{pausen: [[360, 30], [540, 45]], module_aus: {json.dumps([] if stempel_an else ["stempel"])}}};
let stempelDaten = {json.dumps(daten)}, DEMO = null;
const $ = s => s === "#einrichtung" && {json.dumps(einrichtung)} ? {{}} : null;
const sessionStorage = {{w: {{ho_gehen_spaeter: {json.dumps(spaeter)}}}, getItem(k) {{ return this.w[k] ?? null; }}, setItem(k, v) {{ this.w[k] = v; }}}};
const api = async (m, pfad) => {{ log.push(["api", m, pfad]); if (pfad === "/demo") return {{aktiv: {json.dumps(demo)}}};
  return {{tage: [{{datum: "2026-11-20", soll_konto_min: 480, ist_min: 60}}]}}; }};
const modulAn = n => !(KONFIG.module_aus || []).includes(n);
const blattOffen = () => {json.dumps(blatt_offen)};
const hashTeile = () => ["start", {json.dumps(ziel)}].filter(Boolean);
const gehenVergessenBlatt = soll => log.push(["blatt", soll]);"""
        teile = [js_auszug(self.js, n) for n in ("pad", "iso", "hhmm", "pauseAuto", "STEMPEL_VERGESSEN_S", "GEHEN_HINWEIS_VORGABE_MIN", "gehenGrenzeS", "gehenStufe", "gehenSchluessel", "stempelFrueher", "beginnKuenftig", "zeitHeuteIso", "stempelSekunden",
                                                  "GEHEN_SPAETER", "MODUL_GEHEN", "sitzung", "minuten", "KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "nachRegelzeit", "gehenVergessen", "liveErreicht", "gehenVorschlag", "gehenSoll", "gehenVergessenPruefen")]
        prog = "\n".join([attrappen, WANDUHR_OHNE_VERSATZ, 'let gehenGefragt = "";', *teile,
                          f"(async () => {{ const wert = await ({aufruf}); console.log(JSON.stringify({{log, wert}})); }})();"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    def uhr(self, start_datum, sekunden=3600, start_text="08:00"):
        """Stand der Stempeluhr wie GET /api/stempel; t0 ist der feste Zeitpunkt der Attrappe."""
        return {"laeuft": True, "art": "ho", "start": f"{start_datum}T{start_text}:00", "start_text": start_text, "start_datum": start_datum,
                "sekunden": sekunden, "heute": {}, "t0": self.JETZT_MS}

    def heute(self, **k):
        """Uhr mit Beginn am Tag des festen Zeitpunkts (Ortszeit von node)."""
        tag = self.lauf("(() => { const h = new Date(); return iso(h.getFullYear(), h.getMonth() + 1, h.getDate()); })()")["wert"]
        return self.uhr(tag, **k)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_erkennung_vortag_und_ueber_10_stunden(self):
        self.assertTrue(self.lauf("gehenVergessen()", self.uhr("2026-11-20", 600))["wert"])                    # früherer Tag, auch nach kurzer Zeit
        self.assertTrue(self.lauf("gehenVergessen()", self.heute(sekunden=9 * 3600 + 55 * 60 + 1))["wert"])      # ab Werk ab 09:55
        self.assertFalse(self.lauf("gehenVergessen()", self.heute(sekunden=9 * 3600 + 55 * 60))["wert"])         # genau 09:55: noch nicht
        self.assertFalse(self.lauf("gehenVergessen()", {"laeuft": False, "heute": {}})["wert"])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_vorbelegung_aus_der_tagesrechnung(self):
        """Erste Minute, ab der „Gehen“ das restliche Soll bucht, aus den Stücken „live“ des Dienstes (Tagesrechnung: Pflichtpause mit Lücken,
        Kappzeit); höchstens bis zur gegebenen Grenze; nie erreichbar: wo der Zuwachs stehen bleibt; ohne Soll leer."""
        from daten import konfig, stempel
        from tests.vorlage import frisch
        tag = date(2030, 3, 5)                                          # nach regeln.KAPPZEIT_AB, Regeln ab Werk (über 6:00 30 Minuten)

        def v(beginn, soll, bis=1439, vorher=None):
            """Liefert den Vorschlag fürs Gehen bei Beginn, Soll und Grenze, wahlweise mit einem früheren Block."""
            with konfig.eigener_stand():
                db = frisch()
                if vorher:
                    stempel.start(db, "dst", datetime.combine(tag, time(*vorher[0])))
                    stempel.stop(db, datetime.combine(tag, time(*vorher[1])))
                stempel.start(db, "dst", datetime.combine(tag, time(beginn // 60, beginn % 60)))
                live = stempel.status(db, datetime.combine(tag, time(beginn // 60, beginn % 60)))["live"]
            return self.lauf(f"gehenVorschlag({beginn}, {soll}, {bis}, {json.dumps(live)})")["wert"]
        self.assertEqual(v(480, 480), "16:30")                         # 08:00 + 8:00 + 0:30
        self.assertEqual(v(480, 361), "14:31")                         # 6:01 Soll: 30 Minuten Pause, anteilig
        self.assertEqual(v(480, 360), "14:00")                         # genau 6 Stunden: keine Pause
        self.assertEqual(v(610, 240, vorher=((6, 0), (10, 0))), "14:30")   # Beispiel E: Lücke 10 zählt an, Rest 20 (vorher mit pauseAuto 14:10)
        self.assertEqual(v(720, 480), "20:00")                         # ab 12:00 bleibt das Ist um 20:00 stehen (Kappzeit), Soll nie erreicht
        self.assertEqual(v(360, 660), "16:30")                         # Tagesgrenze 10:00 netto: mehr bucht „Gehen“ nicht
        self.assertEqual(v(360, 480, 800), "13:20")                    # am selben Tag nicht nach „jetzt“
        self.assertEqual(v(480, 0), "")                                # freier Tag oder Soll schon erreicht: nichts vorbelegen
        self.assertEqual(self.lauf("gehenVorschlag(450, 480, 1439, [])")["wert"], "")   # ohne Stücke live: leer statt des Beginns (Gate 26.11.2026)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_vorbelegung_ueber_die_zeitumstellung(self):
        """Herbstnacht (Debugging 29.11.2026): Die Stücke zählen echte Minuten, der Sprung des Dienstes verschiebt die Wanduhr ab seiner Minute."""
        live = json.dumps([[0, 0, 1]])
        self.assertEqual(self.lauf(f"gehenVorschlag(30, 180, 1439, {live}, [150, -60])")["wert"], "02:30")   # 00:30 + 180 echte Minuten = 02:30 Winterzeit
        self.assertEqual(self.lauf(f"gehenVorschlag(30, 120, 1439, {live}, [150, -60])")["wert"], "02:30")   # vor dem Sprung: 02:30 Sommerzeit
        self.assertEqual(self.lauf(f"gehenVorschlag(90, 60, 1439, {live}, [30, 60])")["wert"], "03:30")      # Frühjahr: 01:30 + 60 = 03:30 Sommerzeit
        self.assertEqual(self.lauf(f"gehenVorschlag(480, 60, 1439, {live}, [])")["wert"], "09:00")           # ohne Umstellung wie bisher

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_soll_vom_tag_des_beginns(self):
        r = self.lauf("gehenSoll()", self.uhr("2026-11-20", 90000))
        self.assertEqual(r["log"], [["api", "GET", "/monat/2026/11"]])
        self.assertEqual(r["wert"], 420)                               # Soll 8:00 abzüglich der schon gebuchten Stunde

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_fragt_einmal(self):
        r = self.lauf("gehenVergessenPruefen().then(gehenVergessenPruefen)", self.uhr("2026-11-20", 90000))
        self.assertEqual([x for x in r["log"] if x[0] == "blatt"], [["blatt", 420]])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_fragt_nicht(self):
        alt = self.uhr("2026-11-20", 90000)
        faelle = {"Demo": dict(demo=True), "Blatt offen": dict(blatt_offen=True), "Einrichtung": dict(einrichtung=True), "Stempeluhr aus": dict(stempel_an=False),
                  "Später": dict(spaeter=alt["start"]), "Ziel Gehen nachtragen": dict(ziel="stempel")}
        for name, k in faelle.items():
            self.assertNotIn("blatt", [x[0] for x in self.lauf("gehenVergessenPruefen()", alt, **k)["log"]], name)
        self.assertEqual(self.lauf("gehenVergessenPruefen()", self.heute(sekunden=9 * 3600 + 55 * 60))["log"], [])
        self.assertIn(["blatt", 420], self.lauf("gehenVergessenPruefen()", alt, spaeter="2026-11-19T08:00:00")["log"])   # „Später“ galt einer anderen Uhr

    def test_blatt_bucht_ueber_die_route_von_gehen(self):
        b = block(self.js, "function gehenVergessenBlatt(")
        for text in ("<h3>Gehen vergessen?</h3>", "Gehen buchen", "Später", '<label for="gv-ende">${GEHEN_UM}', 'inputmode="numeric"', "esc(stempelTag())"):
            self.assertIn(text, b)
        self.assertIn('$("#gv-buchen").onclick = gesperrt(', b)
        self.assertIn("gehenVergessenBuchen(d.art)", b)
        self.assertIn('$("#gv-spaeter").onclick = gehenSpaeter', b)
        self.assertIn("sitzung.s(GEHEN_SPAETER, stempelDaten.start)", block(self.js, "function gehenSpaeter("))   # „Später“ gilt für die ganze Uhr
        self.assertIn("gehenSenden(", block(self.js, "async function stempelBlatt("))                      # dieselbe Buchung wie „Gehen“ im Blatt
        s = block(self.js, "async function gehenSenden(")
        self.assertIn('api("POST", "/stempel", {aktion: "stop"', s)
        self.assertLess(s.index("stempelUebernehmen(r, true)"), s.index("rueckgaengigZeigen(r, "))
        self.assertIn("|| toast(", s)
        self.assertIn('formFehler($("#s-fehler")', s)

    def test_fragt_beim_oeffnen_und_zurueckkehren(self):
        anlauf = lesen("anlauf.js")
        self.assertIn("stempelLaden().then(gehenVergessenPruefen)", anlauf)
        self.assertRegex(anlauf, r'beimSichtwechsel\(.*stempelZurueck\(\)')
        start = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertLess(start.index("await einrichtungHtml()"), start.index("if (wahl) {"))
        self.assertLess(start.index("if (wahl) {"), start.index("gehenVergessenPruefen()"))   # nicht neben „Erster Start“: die Übersicht endet dort vorher (UX-Prüfung 05.12.2026)

    def dom_lauf(self, aufruf, daten, feld="", konfig=None, dataset=None):
        """Wie lauf, aber mit Feld #gv-ende (Wert feld), Regeln konfig und Attrappen für formFehler, gehenSenden und api (GET /stempel scheitert)."""
        attrappen = f"""
const log = [], EIGEN = "", KONFIG = {json.dumps(konfig or {})};
let stempelDaten = {json.dumps(daten)}, stempelStandNr = 0, gehenGefragt = "x";
const feld = {{value: {json.dumps(feld)}, dataset: {json.dumps(dataset or {})}}};
const $ = s => s === "#gv-ende" ? feld : {{id: s}};
const zeitNorm = t => t.trim();
const formFehler = (box, text, o) => log.push(["formFehler", text]);
const gehenSenden = async a => log.push(["gehenSenden", a]);
const api = async () => {{ throw new Error("weg"); }};
const stempelAnzeige = () => log.push(["anzeige"]);
const gehenVergessenPruefen = async () => log.push(["pruefen", gehenGefragt, stempelDaten && stempelDaten.laeuft]);"""
        teile = [js_auszug(self.js, n) for n in ("pad", "iso", "minuten", "stempelFrueher", "GEHEN_UM", "stempelZurueck", "stempelAuffrischen", "gehenVergessenBuchen", "gehenAm")]
        prog = "\n".join([attrappen, WANDUHR_OHNE_VERSATZ, *teile, f"(async () => {{ const wert = await ({aufruf}); console.log(JSON.stringify({{log, wert}})); }})();"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_leeres_ende_bucht_nicht(self):
        """Ohne Ende buchte der Dienst bis jetzt, also die Nacht mit."""
        r = self.dom_lauf('gehenVergessenBuchen("ho")', self.uhr("2026-11-20", 30000, "23:00"), " ")
        self.assertEqual(r["log"], [["formFehler", "Bitte eintragen, wann du gegangen bist."]])
        r = self.dom_lauf('gehenVergessenBuchen("dst")', self.uhr("2026-11-20", 30000, "23:00"), "01:00")
        self.assertEqual(r["log"], [["gehenSenden", {"art": "dst", "ende": "01:00", "pause": None, "freigabe": False}]])
        uhr, hinweis = self.uhr("2026-11-20", 30000, "23:00"), {"vorschlag": "01:00", "minuten": "120"}   # Herbstnacht: Durchlauf des Vorschlags am Feld
        r = self.dom_lauf('gehenVergessenBuchen("dst")', uhr, "01:00", dataset=hinweis)
        self.assertEqual(r["log"], [["gehenSenden", {"art": "dst", "ende": "01:00", "pause": None, "freigabe": False, "ende_min": 120}]])
        self.assertNotIn("ende_min", self.dom_lauf('gehenVergessenBuchen("dst")', uhr, "01:05", dataset=hinweis)["log"][0][1])   # geändert: nur die Uhrzeit

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_zurueck_ohne_verbindung_behaelt_die_uhr(self):
        r = self.dom_lauf("stempelZurueck()", self.uhr("2026-11-20", 90000))
        self.assertEqual(r["log"], [["pruefen", "", True]])           # Uhr bleibt, Merker zurückgesetzt, trotzdem geprüft

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_datum_des_endes_ueber_mitternacht_und_jahreswechsel(self):
        """Wie POST /api/stempel: mit der Regel „Stempeluhr über Mitternacht erlauben“ liegt bei früherem Tag eine Uhrzeit vor dem Beginn am Tag
        danach (31.12. 22:00 bis 01:00 endet am 01.01.); ohne die Regel (ab Werk, Entscheidung des Entwicklers 24.11.2026) immer am Tag des Beginns."""
        silvester, an = self.uhr("2025-12-31", 90000, "22:00"), {"stempel_mitternacht": True}
        self.assertEqual(self.dom_lauf('gehenAm("01:00")', silvester, konfig=an)["wert"], "01.01.2026")
        self.assertEqual(self.dom_lauf('gehenAm("01:00")', silvester)["wert"], "31.12.2025")
        self.assertEqual(self.dom_lauf('gehenAm("23:00")', silvester, konfig=an)["wert"], "31.12.2025")
        self.assertEqual(self.dom_lauf('gehenAm("")', silvester, konfig=an)["wert"], "31.12.2025")
        schalt = self.uhr("2028-02-28", 90000, "21:00")
        self.assertEqual(self.dom_lauf('gehenAm("00:30")', schalt, konfig=an)["wert"], "29.02.2028")
        self.assertEqual(self.dom_lauf('gehenAm("00:30")', schalt)["wert"], "28.02.2028")
        h = self.heute(start_text="20:00")
        tag = ".".join(reversed(h["start_datum"].split("-")))
        self.assertEqual(self.dom_lauf('gehenAm("01:00")', h)["wert"], tag)   # am selben Tag nie der Tag danach

    def test_schwelle_nur_einmal(self):
        self.assertEqual(len(re.findall(r"10 \* 3600", self.js)), 1)
        self.assertIn("gehenGrenzeS", block(self.js, "function gehenVergessen("))


class AblageWeistDateiAb(unittest.TestCase):
    """Web-App ohne Server (seit 22.11.2026): Weist die Ablage die eigene Datei ab (403, Schreib-Nachweis fehlt oder stimmt nicht), zeigt die Oberfläche
    das wie jeden Sync-Fehler (letzter.ok false, Text in der Karte, rote Wolke), auch wenn sie den Stand später frisch von der App holt."""
    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def lauf(self, status, fehler=None, summe_gleich=False):
        """Führt netzSync mit node aus; Ablage, App und Speicher sind Attrappen. Rückgabe: [Stand von netzSync, Wolke, Stand der App überlagert]."""
        antwort = json.dumps({"fehler": fehler} if fehler is not None else {})
        attrappen = f"""
let ABLAGE_FEHLER = "", NETZ = false, netzLaeuft = false, KEINE_ABLAGE = false, LETZTER_OFFEN = false, wolke = null, rueckId = null;
let NETZ_NOCHMAL = false, NETZ_EIGENE = "", NETZ_LISTE = ""; const ablageAbgelaufen = () => false, ablageAbdruck = () => "", syncSymbolLaden = async () => {{}}, ABLAGE_ANMELDUNG = "x";   // seit 16.12.2026 (Web-Sync)
const autoLokal = () => true;
var aufPages = () => false, githubNochmal = Object.assign(() => {{}}, {{wartet: () => false}}), netzNochmal = () => {{}}, STAFFEL = [], SERVERFEHLER_AB = 500, WIEDERHOLEN_KENNUNG = "wiederholen";   // Debugging 29.11.2026 (syncwdh): Staffel nach Fehlschlag
const PLATTFORM = "browser", EIGEN = true, ABLAGE = "../api/ablage", syncErlaubt = () => true, neuZeichnen = () => {{}};
const speicher = {{l: (k, v) => v, s: () => {{}}}}, dateiBase64 = async () => "QQ==", hexSumme = async () => {json.dumps("gleich" if summe_gleich else "neu")};
const APP = {{passwort: true, konflikte: [], letzter: {{ok: true, zeit: "2026-11-22T10:00:00", uebernommen: 0}}}};
const api = async (m, pfad) => pfad === "/abgleich/nachweis" ? {{nachweis: ""}} : APP;
const syncSymbol = s => {{ wolke = s; }};
const datei = {{ok: true, headers: {{get: () => 'attachment; filename="abgleich-0123456789abcdef.zsich"'}}, blob: async () => ({{}})}};
const fetch = async (url, o = {{}}) => url === ABLAGE ? {{ok: true, json: async () => ({{dateien: [{{name: "abgleich-0123456789abcdef.zsich", summe: "gleich"}}], nachweis: {{salz: "00"}}}})}}
  : url === "api/abgleich/datei" ? datei : {{ok: {json.dumps(status < 400)}, status: {status}, json: async () => ({antwort})}};"""
        teile = [js_auszug(self.js, n) for n in ("NETZ_WARTEN_MS", "netzFrist", "ohneNetz", "ABLAGE_ABGELEHNT", "ablageFehlerText", "mitAblageFehler", "netzSync")]
        prog = "\n".join([attrappen, *teile, "netzSync().then(s => console.log(JSON.stringify([s, wolke, mitAblageFehler(APP)])));"])
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_abgewiesen_mit_text_der_ablage(self):
        text = "Der Speicherort nimmt die Datei dieses Geräts nur an, wenn es das Passwort kennt."
        stand, wolke, spaeter = self.lauf(403, text)
        for s in (stand, wolke, spaeter):
            self.assertEqual((s["letzter"]["ok"], s["letzter"]["fehler"]), (False, text))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_abgewiesen_ohne_text_nimmt_den_eigenen(self):
        for fehler in (None, "", 7):
            stand = self.lauf(403, fehler)[0]
            self.assertEqual(stand["letzter"]["fehler"], "Der Speicherort hat die Datei abgelehnt. Bitte das Passwort prüfen.", fehler)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_angenommen_oder_unveraendert_kein_fehler(self):
        for status, gleich in ((200, False), (403, True)):
            stand, wolke, spaeter = self.lauf(status, "abgewiesen", summe_gleich=gleich)
            for s in (stand, wolke, spaeter):
                self.assertTrue(s["letzter"]["ok"], (status, gleich))

    def test_karte_und_jetzt_nutzen_den_fehler(self):
        self.assertTrue("let s = mitAblageFehler(stand);" in js_auszug(self.js, "syncKarte"))       # syncKarte holt den Stand sonst frisch von der App
        self.assertTrue("s = mitAblageFehler(s);" in js_auszug(self.js, "syncSymbol"))
        self.assertTrue('text = s?.letzter?.ok ? syncErgebnisText({...s.letzter, uebernommen: s.neu}) : ""' in js_auszug(self.js, "syncJetzt"))   # kein „synchronisiert“ neben dem Fehler
        self.assertTrue(json.dumps(sicherung.ABLAGE_NACHWEIS, ensure_ascii=False) in design_pruefung())    # Zustand der Design-Prüfung mit dem echten Text


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class WebAppSyncAutomatik(unittest.TestCase):
    """Review 22.11.2026: Die eigenständige Web-App synchronisierte beim Zurückkehren auch mit „Automatisch synchronisieren“ aus (das Ereignis kam als
    „manuell“ an), und 5 s nach einer Änderung schloss der Sync das offene Rückgängig. Automatische Läufe tragen automatik und warten wie Desktop und Server."""

    def lauf(self, schluss: str, auto: str = "1") -> dict:
        """Führt githubSync, syncBald und githubAutomatik mit Attrappen in node aus; schluss läuft danach (await erlaubt). Rückgabe: gesendete Aufrufe."""
        js = lesen("app.js")
        attrappen = f"""
const PLATTFORM = "browser", LETZTER_OFFEN = false, SYNC_TAKT = 900000, syncErlaubt = () => true, neuZeichnen = () => {{}}, syncSymbol = () => {{}};
let KEINE_ABLAGE = false, NETZ = false, rueckId = null, UHR = null;
var aufPages = () => false, githubNochmal = Object.assign(() => {{}}, {{wartet: () => false}}), netzNochmal = () => {{}}, STAFFEL = [], SERVERFEHLER_AB = 500, WIEDERHOLEN_KENNUNG = "wiederholen";   // Debugging 29.11.2026 (syncwdh): Staffel nach Fehlschlag
const GEMERKT = {{ho_abgleich_auto: {json.dumps(auto)}}}, speicher = {{l: (k, v) => GEMERKT[k] ?? v, s: () => {{}}}};
const HOERER = {{}}, document = {{hidden: false, addEventListener: (t, f) => {{ HOERER[t] = f; }}}};
const SPUR = [], api = async (m, p, b) => {{ SPUR.push([m, p, b]); return m === "GET" ? {{github: true, passwort: true}} : {{letzter: null}}; }};
const netzSync = async (...a) => {{ SPUR.push(["netz", a]); }};
const setInterval = () => 0, setTimeout = f => {{ UHR = f; return 1; }}, clearTimeout = () => {{ UHR = null; }};
const ruhe = () => new Promise(r => setImmediate(r));"""
        teile = [js_auszug(js, n) for n in ("SYNC_BALD_MS", "ZURUECK_ABSTAND_MS", "ohneNetz", "SICHT_AUFGABEN", "beimSichtwechsel", "zurueckGedrosselt", "autoLokal", "githubSync", "githubAutomatisch", "syncNachAenderung", "syncBald", "githubAutomatik")
                 if f"function {n}(" in js or f"const {n} = " in js]
        prog = "\n".join([attrappen, "let BALD = 0, GITHUB_AUTO = null, AUSSTEHEND = false;", *teile, f"(async () => {{ {schluss}; await ruhe(); console.log(JSON.stringify(SPUR)); }})();"])
        with tempfile.TemporaryDirectory() as ordner:
            datei = os.path.join(ordner, "sync.js")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(prog)
            lauf = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    @staticmethod
    def jetzt(spur: list) -> list:
        """Nur die Aufrufe POST /abgleich/jetzt, als ihr Inhalt."""
        return [b for m, *rest in spur if m == "POST" and rest[0] == "/abgleich/jetzt" for b in rest[1:]]

    ZURUECK = ("githubAutomatik(); await ruhe(); SPUR.length = 0; const t = Date.now(); Date.now = () => t + ZURUECK_ABSTAND_MS;"   # höchstens einmal je Minute
               " HOERER.visibilitychange({type: 'visibilitychange'})")

    def test_zurueckkehren_mit_schalter_aus_synchronisiert_nicht(self):
        self.assertEqual(self.jetzt(self.lauf(self.ZURUECK, auto="0")), [])

    def test_zurueckkehren_mit_schalter_an_synchronisiert_als_automatik(self):
        self.assertEqual(self.jetzt(self.lauf(self.ZURUECK)), [{"automatik": True}])

    def test_von_hand_schliesst_rueckgaengig(self):
        self.assertEqual(self.jetzt(self.lauf("await githubSync(true)", auto="0")), [{}])       # „Jetzt synchronisieren“ geht immer und ohne automatik

    def test_nach_aenderung_wartet_solange_rueckgaengig_offen(self):
        spur = self.lauf("rueckId = 'a'; syncBald(); UHR(); await ruhe(); const zweiter = UHR; SPUR.push(['wartet', !!zweiter]);"
                         "rueckId = null; zweiter(); await ruhe()")
        self.assertIn(["wartet", True], spur)                                    # Rückgängig offen: kein Sync, neuer Versuch geplant
        vorher = spur[:spur.index(["wartet", True])]
        self.assertEqual([e for e in vorher if e[0] != "wartet"], [])
        self.assertEqual(self.jetzt(spur), [{"automatik": True}])                # danach wie die Automatik von Desktop und Server
        self.assertIn(["netz", []], spur)

    def test_nach_aenderung_ohne_rueckgaengig(self):
        spur = self.lauf("syncBald(); UHR(); await ruhe()")
        self.assertEqual(self.jetzt(spur), [{"automatik": True}])


class AdminHinterDemAnmeldedienst(unittest.TestCase):
    """Auftrag 18.11.2026: Admins verwalten die Personen (löschen in den Papierkorb, Passwort zurücksetzen, sperren, Admin-Recht, „Neu anlegen“ ein/aus);
    jede Person kann ihren Zugang mit Passwort selbst löschen. Nur hinter dem Anmeldedienst; der Anmeldedienst prüft alle Rechte selbst."""
    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def stueck(self, kopf):
        """Liefert den Abschnitt von app.js ab dem Kopf bis zum Ende der Funktion."""
        f = self.js[self.js.index(kopf):]
        return f[:f.index("\n}\n")]

    def test_admin_nur_mit_kopf(self):
        self.assertIn('r.headers.get("X-Zeiterfassung-Admin") === "1"', self.js)
        k = self.stueck("async function adminKarte(")
        self.assertIn("if (!PERSON || !ADMIN) return", k)
        self.assertIn('fetch("anmeldedienst/personen"', k)
        self.assertIn("esc(p.anzeige)", k)
        self.assertIn("esc(p.benutzer)", k)
        self.assertIn("korbDatum(k.datum)", k)                             # Anmeldedienst liefert JJJJ-MM-TTTHH:MM und Bytes
        self.assertIn("korbGroesse(k.groesse)", k)
        self.assertIn("await adminKarte()", self.stueck("async function einstGeraete("))

    def test_groesse_mit_festem_leerzeichen(self):
        """Zahl und Einheit einer Dateigröße trennt ein geschütztes Leerzeichen: „1,2“ und „MB“ brachen am Handy sonst auf zwei Zeilen (Bildfund 2)."""
        self.assertEqual(js_ausfuehren(("korbGroesse",), "", "[korbGroesse(1258291), korbGroesse(2048), korbGroesse(0)]"),
                         ["1,2 MB", "2 KB", "1 KB"])
        self.assertIn("1024))} KB</option>", lesen("seiten/sicherung.js"))

    def test_admin_aktionen_gehen_an_den_anmeldedienst(self):
        for name, pfad in (("adminLoeschen", "loeschen"), ("adminPasswort", "passwort-zuruecksetzen"), ("adminSperren", "sperren"),
                           ("adminRolle", "rolle"), ("adminNeuAnlegen", "neu-anlegen"), ("adminPapierkorbLeeren", "papierkorb/leeren"), ("adminPapierkorbZurueck", "papierkorb/zurueck")):
            self.assertIn(f'"anmeldedienst/admin/{pfad}"', self.stueck(f"async function {name}("), name)
        self.assertIn("frage(", self.stueck("async function adminLoeschen("))
        self.assertIn("frage(", self.stueck("async function adminPapierkorbLeeren("))

    def test_einmal_code_einmal_im_blatt(self):
        """Sperre aus b75df3d: Nach Zurücksetzen und Wiederherstellen liefert der Anmeldedienst den Einmal-Code im Kopf X-Zeiterfassung-Code.
        Die Verwaltung zeigt ihn einmal im Blatt (Text nur per textContent, nie als HTML), mit Kopierknopf und „Fertig“; jedes Schließen leert das Blatt."""
        self.assertIn('const CODE_KOPF = "X-Zeiterfassung-Code";', self.js)
        senden = self.stueck("async function adminSenden(")
        self.assertIn("r.headers.get(CODE_KOPF)", senden)
        self.assertIn("codeBlatt(", senden)
        blatt = self.stueck("function codeBlatt(")
        self.assertIn('$("#ad-code").textContent = code', blatt)
        self.assertNotIn("${code}", blatt)
        self.assertIn("Code kopieren", blatt)
        self.assertIn("Fertig", blatt)
        self.assertIn("blattZuRueck", blatt)                                 # Esc, Tipp daneben, „Fertig“: der Code bleibt nicht im DOM
        self.assertIn("replaceChildren()", blatt)
        self.assertIn("navigator.clipboard.writeText", self.stueck("async function codeKopieren("))
        for name in ("adminPasswort", "adminPapierkorbZurueck"):
            self.assertRegex(self.stueck(f"async function {name}("), r"adminSenden\([^)]*(wer|benutzer)\)", name)
        self.assertIn('kl("adminPasswort", p.id, p.anzeige)', self.stueck("async function adminKarte("))

    def test_selbst_loeschen_mit_passwort(self):
        f = self.stueck("async function selbstLoeschen(")
        self.assertIn('"anmeldedienst/selbst-loeschen"', f)
        self.assertIn("ps-loeschen-pw", f)
        self.assertIn('type="password" id="ps-loeschen-pw"', self.stueck("function personKarte("))


class BenutzernameInDerApp(unittest.TestCase):
    """Auftrag 18.11.2026: Der Benutzername ist in der App änderbar (die Person hängt an ihrer festen ID).
    Der Anmeldedienst meldet ihn im Kopf X-Zeiterfassung-Benutzer; geändert wird über POST anmeldedienst/benutzer mit JSON-Kopf."""
    def test_benutzername_feld_und_senden(self):
        js = lesen("app.js")
        self.assertIn('r.headers.get("X-Zeiterfassung-Benutzer")', js)
        f = js[js.index("function personKarte("):]
        f = f[:f.index("\n}\n")]
        self.assertIn('id="ps-benutzer"', f)
        self.assertIn('autocomplete="username"', f)
        self.assertIn("esc(BENUTZER)", f)
        # N2: mit E-Mail-Versand nimmt der Anmeldedienst kein @ im Benutzernamen; das Feld sagt das, statt eine Adresse anzubieten
        self.assertIn('<label for="ps-benutzer">Benutzername</label>', f)
        self.assertIn('aria-describedby="ps-benutzer-hinweis"', f)
        self.assertIn('<p class="hinweis" id="ps-benutzer-hinweis">${BENUTZER_HINWEIS}</p>', f)
        self.assertIn("ohne @", js[js.index("const BENUTZER_HINWEIS"):][:300])
        g = js[js.index("async function benutzerAendern("):]
        g = g[:g.index("\n}\n")]
        self.assertIn('anAnmeldedienst("anmeldedienst/benutzer"', g)


class SyncWegeHinterDemAnmeldedienst(unittest.TestCase):
    """Hinter dem Anmeldedienst (PERSON gesetzt) synchronisieren Desktop und Android mit Anmeldedaten, iPhone und iPad über die Web-App /mobil/ desselben Servers
    (server.py liefert /mobil/ bei Plattform server, test_anmeldedienst test_mobil_und_ablage); kein Weg über GitHub als einziger für iPhone."""
    def test_anmeldedienst_eigene_wege(self):
        js = lesen("app.js")
        wege = block(js, "const WEGE = {")
        self.assertNotIn("anmeldedienst: []", wege)   # seit 18.11.2026 synchronisieren Desktop und Android mit Anmeldung
        self.assertIn("/mobil/", wege[wege.index("anmeldedienst:"):])
        self.assertNotIn("anmeldedienst:", js[js.index("const WEGE_NICHT = {"):][:1500])
        self.assertIn('wegeHtml(PERSON ? "anmeldedienst" : fern ? "fern"', js)

    def test_hilfe_iphone_ueber_mobil(self):
        """Hilfe: iPhone und iPad nehmen hinter der Anmeldung die Web-App /mobil/ des Servers, nicht GitHub."""
        text = lesen("seiten/hilfe.js")
        eintrag = text[text.index("  anmeldedienst: {"):]
        eintrag = eintrag[:eintrag.index("`},")]
        self.assertIn("/mobil/", eintrag)
        self.assertNotIn("über GitHub", eintrag)


class AkzentVorschauNachFarbwechsel(unittest.TestCase):
    """Design-Prüfung 18.11.2026: Nach „Hell“/„Dunkel“ blieb die Schrift der Akzent-Vorschau für den alten Hintergrund gerechnet
    (Kontrast 2,0). Seit 25.11.2026 setzt kein Skript mehr Werte in die Vorschau: Sie nimmt die Variablen, die darstellung() bei jedem Wechsel neu rechnet."""
    def test_vorschau_ohne_eigene_werte(self):
        js = lesen("app.js")
        self.assertNotIn("akzentVorschau", js)
        self.assertNotRegex(js, r'setProperty\("--v[tfu]?"')


class AbmeldenHinterDemAnmeldedienst(unittest.TestCase):
    """Seit 18.11.2026: Läuft die App hinter dem Anmeldedienst (Anmeldung auf der NAS), nennt dieser die Person im Kopf X-Zeiterfassung-Person.
    Nur dann gibt es „Abmelden“ im Menü und als Symbol in der Leiste; ohne Anmeldedienst ändert sich nichts."""
    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def test_kopf_wird_gelesen_und_name_maskiert(self):
        self.assertIn('r.headers.get("X-Zeiterfassung-Person")', self.js)
        f = self.js[self.js.index("function abmeldenKnopf("):]
        f = f[:f.index("\n}\n")]
        self.assertIn("esc(", f)                                         # der Name kommt von außen: nie ungeprüft ins HTML
        self.assertIn("if (PERSON", f)                                   # nur einmal einsetzen
        self.assertIn('id="abmelden-knopf"', f)                      # Symbol im Kopf (sichtbar nach dem Token --kopf-abmelden)
        self.assertIn('kl("personAbmelden")}>${sym("abmelden")}<span>Abmelden', self.js)   # im Menü am Handy

    def test_andere_person_leert_die_gemerkten_seiten(self):
        """Gleicher Browser, andere Person: die gemerkten Seiten der vorigen Person dürfen nicht kurz aufblitzen."""
        f = self.js[self.js.index("function personPruefen("):]
        f = f[:f.index("\n}\n")]
        self.assertIn('speicher.l("ho_person"', f)
        self.assertIn("seitenCacheLeeren()", f)
        start = self.js.index("personPruefen((document.cookie")
        self.assertLess(start, self.js.index("\ndarstellung();\ntoastFeld();"))        # vor dem ersten Zeichnen

    def test_abgelaufene_anmeldung_leert_die_gemerkten_seiten(self):
        """Sicherheitsprüfung 19.11.2026: Läuft die Anmeldung ab oder meldet sich die Person an der Anmeldeseite ab, fehlt das Cookie ho_person.
        Die gemerkten Seiten der vorigen Person blieben dann liegen und erschienen ohne Verbindung ohne Anmeldung. Je Fall: [vorher gemerkt, Cookie]
        -> [geleert, danach gemerkt]. Ohne Anmeldedienst (nie eine Person gemerkt, kein Cookie) ändert sich nichts."""
        vorab = ("const lager = {}; let geleert = 0; const seitenCacheLeeren = () => { geleert++; };"
                 "const speicher = {l: (k, v) => lager[k] ?? v, s: (k, v) => { lager[k] = v; }};"
                 "const lauf = (vorher, person) => { geleert = 0; lager.ho_person = vorher; personPruefen(person); return [geleert, lager.ho_person]; };")
        aus = js_ausfuehren(("personPruefen",), vorab, '[lauf("a", ""), lauf("a", "b"), lauf("a", "a"), lauf("", ""), lauf("", "a")]')
        self.assertEqual(aus, [[1, ""], [1, "b"], [0, "a"], [0, ""], [0, "a"]])

    def test_anzeigename_in_der_app_aendern(self):
        """Auftrag 18.11.2026: Personen haben beim Anmeldedienst eine ID, der Klarname ist nur die Anzeige und lässt sich in der App ändern.
        Die Karte gibt es nur hinter dem Anmeldedienst (PERSON gesetzt); gesendet wird an den Anmeldedienst, nicht an die App."""
        f = self.js[self.js.index("function personKarte("):]
        f = f[:f.index("\n}\n")]
        self.assertIn("if (!PERSON) return", f)
        self.assertIn("esc(PERSON)", f)
        g = self.js[self.js.index("async function personUmbenennen("):]
        g = g[:g.index("\n}\n")]
        self.assertIn('anAnmeldedienst("anmeldedienst/name"', g)
        s = self.js[self.js.index("async function anAnmeldedienst("):]
        s = s[:s.index("\n}\n")]
        self.assertIn("fetch(pfad", s)
        self.assertIn('"Content-Type": "application/json"', s)
        self.assertIn("formFehler(", s)                                    # Fehlertext des Anmeldedienstes maskiert am Feld anzeigen
        self.assertIn("personKarte()", block(self.js, "async function einstGeraete("))          # Unterseite „Geräte und Anmeldung“ (Runde 2.5)

    def test_abmelden_geht_an_den_anmeldedienst_mit_json_kopf(self):
        f = self.js[self.js.index("async function personAbmelden("):]
        f = f[:f.index("\n}\n")]
        self.assertIn('fetch("abmelden"', f)
        self.assertIn('"Content-Type": "application/json"', f)
        self.assertIn("personAbmelden", self.js[self.js.index("const AKTIONEN = {"):][:4000])


class OhneVerbindung(unittest.TestCase):
    """Prüft das Verhalten ohne Verbindung: Dienst-Skript, Daten in Ruhe und letzte Seite bleibt stehen."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner im Hintergrund."""
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def holen(self, pfad):
        """Ruft den Pfad per GET ab und liefert Status, Kopfzeilen und Inhalt."""
        with urllib.request.urlopen(f"http://127.0.0.1:{self.httpd.server_address[1]}{pfad}") as r:
            return r.status, r.headers, r.read()

    def test_dienst_skript_wird_ausgeliefert_und_nie_behalten(self):
        status, kopf, inhalt = self.holen("/sw.js")
        self.assertEqual((status, kopf["Cache-Control"]), (200, "no-cache"))       # der Browser fragt jedes Mal nach: eine neue Fassung kommt sofort an
        self.assertIn("javascript", kopf["Content-Type"])
        self.assertEqual(self.holen("/start-390x844-3-dunkel.png")[1]["Content-Type"], "image/png")

    def test_dienst_skript_laesst_die_daten_in_ruhe(self):
        """Das Dienst-Skript hält nur die Oberfläche bereit. Anfragen an die Daten (api/) fasst es nicht an: Nie zeigt die App alte Zahlen als neu,
        nie liegt ein Eintrag in einem Zwischenspeicher. Geladen wird zuerst aus dem Netz, nur ohne Verbindung aus dem Gerät."""
        sw = lesen("sw.js")
        self.assertIn('if (ev.request.method !== "GET" || url.origin !== self.location.origin || datei.startsWith("api/") || datei === "health") return;', sw)
        self.assertIn("fetch(ev.request).then(", sw)
        self.assertNotRegex(sw, r"https?://")
        dateien = re.search(r"const DATEIEN = \[([^\]]+)\]", sw)[1].replace('"', "").replace(" ", "").split(",")
        self.assertLessEqual(set(buendel.NAMEN), set(dateien))                   # Skripte und Stile als Bündel, die der Dienst baut
        for datei in set(dateien) - set(buendel.NAMEN):
            self.assertTrue(os.path.isfile(os.path.join(WEB, datei or "index.html")), datei)

    def test_oberflaeche_meldet_sich_nur_auf_dem_server_an(self):
        """Desktop- und Android-Fassung laufen auf einem Port, der bei jedem Start wechselt; die eigenständige Web-App hat ihr eigenes Dienst-Skript."""
        js = lesen("app.js")
        self.assertIn('if (PLATTFORM === "server" && "serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});', js)

    def test_ohne_verbindung_bleibt_die_letzte_seite_stehen(self):
        js = lesen("app.js")
        self.assertIn('Keine Verbindung</b><span class="band-lang"> · Anzeige vom letzten Stand, Eintragen geht erst wieder mit Verbindung', js)   # am Handy einzeilig (D12)
        # Prüfer 09.12.: bei offener Eingabe nur ein Band „Keine Verbindung“ ersetzen; einen neuen Stand meldet der Sync danach selbst (neuZeichnen)
        self.assertIn('window.addEventListener("online", () => { OHNE_NETZ = false; if (!eingabeOffen()) zeigen(); else if ($("#inhalt .ohne-netz")) neuerStandHinweis(); netzZurueck(); });', js)
        self.assertIn("e.ohneNetz = true", js)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class EingabenBleibenBeimNeuzeichnen(unittest.TestCase):
    """Web-Funde 1, 2, 13, 16 (08.12.2026): Netzwechsel und Sync im Hintergrund zeichnen nie über ungespeicherte Eingaben; der Satz
    „Deine Eingabe ist nicht gespeichert“ erscheint nur bei Schreibzugriffen."""
    GRUNDLAGE = lesen("grundlage.js")

    def node(self, prog: str):
        """Führt prog mit node aus und liefert die eine JSON-Zeile, die es ausgibt."""
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)

    def ohne_netz(self, methode: str) -> str:
        """Meldung von api(methode) bei scheiterndem fetch."""
        teile = [js_auszug(self.GRUNDLAGE, n) for n in ("KEINE_VERBINDUNG", "KEINE_VERBINDUNG_LADEN", "RUECKGAENGIG_ENDE", "VORSCHAU_ENDE", "api")]
        return self.node("\n".join(["let SCHREIBEN_OFFEN = 0, EIGENE_AENDERUNG_BIS = 0;", 'globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };', *teile,
                                    f'api("{methode}", "/tag", {{}}).catch(e => console.log(JSON.stringify(e.message)));']))

    def test_laden_ohne_netz_ohne_satz_zur_eingabe(self):
        self.assertNotIn("Deine Eingabe", self.ohne_netz("GET"))
        self.assertIn("Deine Eingabe ist nicht gespeichert", self.ohne_netz("PUT"))

    def neu_zeichnen(self, geaendert: bool, fokus: str = "BODY") -> dict:
        """Ruft neuZeichnen() mit einem Formular in #inhalt auf (geaendert: ungespeicherte Eingabe, fokus: Tag des fokussierten Elements) und meldet,
        ob neu gezeichnet wurde und welches Band kam."""
        teile = [js_auszug(self.GRUNDLAGE, n) for n in ("NEUER_STAND_BAND", "eingabeOffen", "neuerStandHinweis", "regelnHolen", "neuZeichnen")]
        vorab = f"""let gezeichnet = 0, band = "", KONFIG = {{}}; const planBlattNachziehen = () => {{}};
const kl = n => `data-klick="${{n}}"`, seitenCacheLeeren = () => {{}}, navAnpassen = () => {{}}, seitenName = () => "einstellungen", zeigen = () => {{ gezeichnet++; }};
const api = async () => ({{werte: {{}}}});
const inhalt = {{dataset: {json.dumps({"geaendert": "1"} if geaendert else {})}, querySelector: () => null, insertAdjacentHTML: (o, h) => {{ band += h; }}}};
const blattOffen = () => false, $ = s => s === "#inhalt" ? inhalt : null;
globalThis.document = {{activeElement: {{tagName: "{fokus}"}}}};"""
        return self.node("\n".join([vorab, *teile, "const r = neuZeichnen(); setTimeout(() => console.log(JSON.stringify({r: !!r, gezeichnet, band})), 0);"]))

    def test_ungespeicherte_eingabe_bleibt_mit_hinweis(self):
        e = self.neu_zeichnen(True)
        self.assertEqual((e["r"], e["gezeichnet"]), (False, 0))
        self.assertIn("Neuer Stand", e["band"])
        self.assertIn('data-klick="zeigen"', e["band"])
        self.assertNotIn("bis du speicherst", e["band"])     # Prüfer 09.12.: stimmt nicht, wenn das Feld schon beim Ändern gespeichert hat

    def test_netz_zurueck_mit_eingabe_ersetzt_band_ohne_netz(self):
        """Prüfer 09.12.: Kommt das Netz bei offener Eingabe zurück, darf „Keine Verbindung“ nicht stehen bleiben; dafür kommt „Neuer Stand“."""
        teile = [js_auszug(self.GRUNDLAGE, n) for n in ("NEUER_STAND_BAND", "neuerStandHinweis")]
        vorab = """let band = "", weg = 0;
const blattOffen = () => false;
const kl = n => `data-klick="${n}"`, inhalt = {insertAdjacentHTML: (o, h) => { band += h; }};
const $ = s => ({"#inhalt": inhalt, "#inhalt .ohne-netz": {remove: () => { weg++; }}})[s] ?? null;"""
        e = self.node("\n".join([vorab, *teile, "neuerStandHinweis(); console.log(JSON.stringify({weg, band}));"]))
        self.assertEqual(e["weg"], 1)
        self.assertIn("Neuer Stand", e["band"])
        self.assertIn('const OHNE_NETZ_BAND =`<div class="demo-band ohne-netz"', self.GRUNDLAGE)

    def test_nur_fokus_ohne_hinweis(self):
        """Prüfer 09.12.: Fokus auf einem Schalter, der schon gespeichert hat: nicht neu zeichnen, aber auch kein Band (es verschob die Seite unter dem Finger)."""
        e = self.neu_zeichnen(False, "INPUT")
        self.assertEqual((e["r"], e["gezeichnet"], e["band"]), (False, 0, ""))

    def merken(self, *kennzeichen: str, seite: str = "einstellungen") -> bool:
        """Ruft eingabeMerken() für ein Feld auf, das genau die einfachen Selektoren kennzeichen erfüllt; meldet, ob der Merker gesetzt ist."""
        anlauf = lesen("anlauf.js")
        vorab = f"""const inhalt = {{dataset: {{}}}}, $ = s => s === "#inhalt" ? inhalt : null, seitenName = () => "{seite}";
const ziel = {{matches: s => s.split(/,\\s*/).some(t => {json.dumps(list(kennzeichen))}.includes(t))}};"""
        teile = [js_auszug(anlauf, n) for n in ("OHNE_MERKER", "eingabeMerken")]
        return self.node("\n".join([vorab, *teile, 'eingabeMerken({target: ziel}); console.log(JSON.stringify("geaendert" in inhalt.dataset));']))

    def test_auswahl_und_haken_im_formular_setzen_merker(self):
        """Prüfer 09.12.: Auswahl und Haken vor einem eigenen „Speichern“ (#kk-dienst, #dv-wahl, #dv-ansparen) sind ungespeichert, auch ohne Fokus."""
        self.assertTrue(self.merken("select", "#kk-dienst"))
        self.assertTrue(self.merken("select", "#dv-wahl", "[data-wechsel=dienstEigenWahl]"))
        self.assertTrue(self.merken("input", "[type=checkbox]", "#dv-ansparen"))
        self.assertTrue(self.merken("input", "#nk-name"))

    def test_suche_und_schalter_nur_fuer_dieses_geraet_ohne_merker(self):
        """Suchfelder filtern nur; Schalter, die gleich im Gerät speichern (ohne Schreibzugriff), setzen keinen Merker, sonst käme das Band ohne Grund."""
        self.assertFalse(self.merken("input", "[type=search]", "#hilfe-suche", seite="hilfe"))
        self.assertFalse(self.merken("select", "#s-art", seite="suche"))
        self.assertFalse(self.merken("input", "[type=checkbox]", "[data-nur-geraet]"))
        for wechsel, datei in (("abmeldeFrageSchalten", "seiten/einstellungen_aussehen.js"), ("kuerzelSchalten", "seiten/einstellungen_aussehen.js"),
                               ("uebersichtZeigen", "seiten/einstellungen_aussehen.js"), ("neuSchalten", "darstellung.js")):
            self.assertIn(f'data-wechsel="{wechsel}" data-nur-geraet', lesen(datei), wechsel)

    def speichern_dann_zeichnen(self, methode: str, pfad: str, status: int) -> dict:
        """Getippte Eingabe (Merker gesetzt), dann api(methode, pfad) mit Antwort status, dann neuZeichnen(): Merker danach, neu gezeichnet?"""
        teile = [js_auszug(self.GRUNDLAGE, n) for n in ("KEINE_VERBINDUNG", "KEINE_VERBINDUNG_LADEN", "RUECKGAENGIG_ENDE", "VORSCHAU_ENDE", "eingabeGespeichert", "api",
                                                         "NEUER_STAND_BAND", "eingabeOffen", "neuerStandHinweis", "regelnHolen", "neuZeichnen")]
        vorab = f"""const planBlattNachziehen = () => {{}}; let SCHREIBEN_OFFEN = 0, gezeichnet = 0, KONFIG = {{}}, EIGENE_AENDERUNG_BIS = 0; const SERVERFEHLER_AB = 500, NICHT_BEREIT_STATUS = 503, EIGENE_GILT_MS = 10000;
const abmeldenKnopf = () => {{}}, syncBald = () => {{}}, fehlerMerken = () => {{}}, seitenCacheLeeren = () => {{}}, navAnpassen = () => {{}}, blattOffen = () => false;
const kl = n => `data-klick="${{n}}"`, seitenName = () => "einstellungen", zeigen = () => {{ gezeichnet++; }};
const inhalt = {{dataset: {{geaendert: "1"}}, querySelector: () => null, insertAdjacentHTML: () => {{}}}}, $ = s => s === "#inhalt" ? inhalt : null;
globalThis.document = {{activeElement: {{tagName: "BODY"}}}};
globalThis.fetch = async (url, o) => ({{ok: {status} < 400, status: {status}, headers: {{get: () => null}}, json: async () => (url === "api/konfig" ? {{werte: {{}}}} : {{}})}});"""
        nachher = f"""api("{methode}", "{pfad}", {{}}).catch(() => {{}}).finally(() => {{ const merker = "geaendert" in inhalt.dataset, r = !!neuZeichnen();
  setTimeout(() => console.log(JSON.stringify({{merker, r, gezeichnet}})), 0); }});"""
        return self.node("\n".join([vorab, *teile, nachher]))

    def test_gespeichert_dann_zeichnet_sync_wieder_neu(self):
        """Prüfer 09.12.: Name tippen, „Speichern“ (PUT ok, ohne zeigen()): der nächste Sync zeichnet neu statt „Neuer Stand“ zu melden."""
        self.assertEqual(self.speichern_dann_zeichnen("PUT", "/person/nachweis", 200), {"merker": False, "r": True, "gezeichnet": 1})

    def an_anmeldedienst(self, status: int) -> bool:
        """Getippte Eingabe (Merker gesetzt), dann anAnmeldedienst() mit Antwort status; meldet, ob der Merker danach noch steht."""
        teile = [js_auszug(self.GRUNDLAGE, "eingabeGespeichert"), js_auszug(lesen("seiten/einstellungen_geraete.js"), "anAnmeldedienst")]
        vorab = f"""const KEINE_VERBINDUNG = "x", formFehler = () => {{}};
const inhalt = {{dataset: {{geaendert: "1"}}}}, box = {{innerHTML: ""}}, $ = s => ({{"#inhalt": inhalt, "#ps-meldung": box}})[s] ?? null;
globalThis.fetch = async () => ({{ok: {status} < 400, status: {status}, json: async () => ({{}})}});"""
        return self.node("\n".join([vorab, *teile, 'anAnmeldedienst("anmeldedienst/name", {name: "A"}, "", "", "#ps-name").then(() => console.log(JSON.stringify("geaendert" in inhalt.dataset)));']))

    def test_anmeldedienst_gespeichert_loescht_merker(self):
        """Prüfer 09.12.: Name oder Benutzername beim Anmeldedienst gespeichert (eigenes fetch, nicht api()): Merker weg, sonst kommt „Neuer Stand“ ohne Grund."""
        self.assertFalse(self.an_anmeldedienst(200))
        self.assertTrue(self.an_anmeldedienst(400))

    def test_fehler_oder_sync_im_hintergrund_lassen_merker(self):
        """Ein abgelehntes Speichern und Schreibzugriffe, die von selbst laufen (Sync, Ende des Rückgängig-Hinweises), lassen die Eingabe geschützt."""
        for methode, pfad, status in (("PUT", "/person/nachweis", 400), ("POST", "/abgleich/jetzt", 200), ("POST", "/rueckgaengig/ende", 200)):
            self.assertEqual(self.speichern_dann_zeichnen(methode, pfad, status), {"merker": True, "r": False, "gezeichnet": 0}, pfad)

    def test_vorschau_laesst_merker(self):
        """F25: Eine Vorschau speichert nichts (Rückfrage beim Speichern der Regeln, Planblatt): Nach „Zurück“ bleiben die Eingaben geschützt."""
        for pfad in ("/konfig/vorschau", "/planung/vorschau", "/krank/vorschau"):
            self.assertEqual(self.speichern_dann_zeichnen("POST", pfad, 200), {"merker": True, "r": False, "gezeichnet": 0}, pfad)

    def test_ohne_eingabe_wird_neu_gezeichnet(self):
        e = self.neu_zeichnen(False)
        self.assertEqual((e["r"], e["gezeichnet"], e["band"]), (True, 1, ""))

    def test_eingabe_merkt_sich_zeigen_vergisst(self):
        js = lesen("anlauf.js")
        self.assertIn('$("#inhalt").addEventListener("input", eingabeMerken);', js)
        self.assertIn('delete $("#inhalt").dataset.geaendert;', js_auszug(self.GRUNDLAGE, "zeigen"))

    def test_je_ereignis_ein_handler_ohne_blindes_zeigen(self):
        js = lesen("anlauf.js")
        for ereignis in ("online", "offline", "toggle"):
            self.assertEqual(js.count(f'addEventListener("{ereignis}"'), 1, ereignis)
        for zeile in (z for z in js.splitlines() if 'addEventListener("online"' in z or 'addEventListener("offline"' in z):
            self.assertIn("eingabeOffen()", zeile)


class EigenstaendigeWebApp(unittest.TestCase):
    """Die Fassung ohne Server: dieselbe Oberfläche, derselbe Python-Code, nur eine andere Anbindung (mobil/web)."""
    ANBINDUNG = os.path.join(HIER, "..", "mobil", "web")

    def test_startseite_laedt_ueber_start_js_und_nur_von_der_eigenen_adresse(self):
        html = web_bauen.startseite(lesen("index.html"))
        self.assertIn(f'<script src="start.js?v={server.VERSION}"></script>', html)
        for skript in skripte():                                                   # die Skripte der Oberfläche lädt start.js nach, nicht die Seite selbst
            self.assertNotIn(f'src="{skript}"', html)
        csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html)[1]
        for regel in ("default-src 'self'", "script-src 'self' 'wasm-unsafe-eval'", "connect-src 'self'", "object-src 'none'"):
            self.assertIn(regel, csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertIn("connect-src 'self' https://api.github.com;", csp)     # seit 20261117, Auftrag: nur der Sync über GitHub, nur als Verbindung, nie als Skript
        self.assertNotRegex(csp.replace("connect-src 'self' https://api.github.com;", ""), r"https?:|\*")

    def test_app_zip_enthaelt_den_unveraenderten_code(self):
        paket = web_bauen.app_zip()
        self.assertEqual(paket, web_bauen.app_zip())                    # gleiche Quellen, gleiche Datei
        app = os.path.join(HIER, "..", "app")
        with zipfile.ZipFile(io.BytesIO(paket)) as z:
            namen = set(z.namelist())
            self.assertEqual(namen, {os.path.relpath(p, app).replace(os.sep, "/") for p in web_bauen.python_quellen(app)} | {"web_start.py"})
            for name in ("kern/regeln.py", "kern/urlaub.py", "kern/woche.py", "kern/bericht.py", "server.py", "daten/aes.py"):
                self.assertEqual(z.read(name), roh(name, app), name)

    def test_app_zip_ohne_desktop_starter(self):
        """desktop.py startet nur die Windows-Fassung; die Web-App erreicht ihn nie (Plattform dort nie „desktop“). buendel.py bleibt: server.py importiert es."""
        with zipfile.ZipFile(io.BytesIO(web_bauen.app_zip())) as z:
            namen = set(z.namelist())
        self.assertNotIn("desktop.py", namen)
        self.assertIn("buendel.py", namen)

    def test_dienst_skript_kennt_jede_datei_mit_pruefsumme(self):
        seite = {"index.html": b"a", "app.js": b"b", "pyodide/pyodide.asm.wasm": b"c"}
        sw = web_bauen.dienst_skript(seite).decode("utf-8")
        self.assertIn(f'const VERSION = "{server.VERSION}";', sw)
        liste = json.loads(re.search(r"const DATEIEN = (\{[^}]+\});", sw)[1])
        self.assertEqual(set(liste), set(seite))
        self.assertEqual(liste["app.js"], web_bauen._summe(b"b")[:16])
        self.assertNotIn("__", sw.split("const LAGER")[0])

    def test_anbindung_laedt_nichts_von_fremden_adressen(self):
        verboten = re.compile(r"https?://|[\"'`(]//[a-z0-9]|\bWebSocket\b|\bEventSource\b|\bXMLHttpRequest\b|sendBeacon|\beval\(|new Function")
        # einzige Ausnahme: die Liste erlaubter Ziele im Rechenkern nennt die GitHub-Adresse (CLAUDE.md) und umhüllt dafür XMLHttpRequest
        erlaubt = ('"https://api.github.com"', "XMLHttpRequest.prototype.open")
        for name in ("start.js", "kern.js", "sw.js", "start.css"):
            text = lesen(name, self.ANBINDUNG)
            for e in erlaubt if name == "kern.js" else ():
                text = text.replace(e, "")
            self.assertIsNone(verboten.search(text), name)
        self.assertIn('if (datei.startsWith("api/") || datei === "health") return ev.respondWith(anPython(ev, "/" + datei + url.search));', lesen("sw.js", self.ANBINDUNG))

    def test_server_dienst_skript_kommt_nicht_in_die_web_app(self):
        self.assertIn("sw.js", web_bauen.NICHT_AUS_WEB)

    def test_pyodide_ist_mit_pruefsummen_festgelegt(self):
        self.assertRegex(web_bauen.KERN[1], r"^[0-9a-f]{64}$")
        self.assertRegex(web_bauen.EIGENER_KERN[1], r"^[0-9a-f]{64}$")
        self.assertEqual(set(web_bauen.PAKETE), {"pycryptodome"})          # seit Pyodide 314 nur noch AES-GCM und PBKDF2, kein OpenSSL
        for summe in web_bauen.PAKETE.values():
            self.assertRegex(summe, r"^[0-9a-f]{64}$")

    def _eigenen_kern_holen(self, archiv: bytes = None) -> str:
        """pyodide_holen mit leerem Lager ohne Netz, nur der offizielle Teil (Lock-Datei) liegt schon da; archiv: Inhalt des eigenen Archivs, None = fehlt.
        -> Text des Abbruchs."""
        with tempfile.TemporaryDirectory() as lager:
            open(os.path.join(lager, "pyodide-lock.json"), "w").close()
            pfad = os.path.join(lager, web_bauen.EIGENER_KERN[0])
            if archiv is not None:
                with open(pfad, "wb") as f:
                    f.write(archiv)
            with mock.patch.dict(os.environ, {web_bauen.EIGENER_KERN_ORT: pfad}), \
                    mock.patch.object(web_bauen, "_laden", side_effect=AssertionError("kein Netz")), self.assertRaises(SystemExit) as abbruch:
                web_bauen.pyodide_holen(lager)
        return str(abbruch.exception)

    def test_fehlender_eigener_kern_nennt_die_bauanleitung(self):
        """Den Kern mit neuer SQLite gibt es nicht zum Herunterladen: Fehlt sein Archiv, sagt der Bau, wie es entsteht und wo es liegen muss."""
        text = self._eigenen_kern_holen()
        self.assertIn("pyodide_sqlite_bauen.sh", text)
        self.assertIn(web_bauen.EIGENER_KERN_ORT, text)

    def test_eigener_kern_mit_falscher_summe_bricht_ab(self):
        """Ein verändertes Archiv kommt nicht ins Lager."""
        self.assertIn("Prüfsumme stimmt nicht", self._eigenen_kern_holen(b"kein Archiv"))

    def test_lager_mit_offiziellem_kern_stellt_sich_um(self):
        """Ein Lager von vor dem eigenen Bau (offizielle Kern-Dateien, Summen aus OFFIZIELLER_KERN) bricht den Bau nicht ab: pyodide_holen tauscht
        die Dateien gegen den eigenen Kern. Eine andere, veränderte Datei bricht weiter ab (test_sicherheit_weitergabe.PyodideLager)."""
        lager = os.path.join(web_bauen.QUELLE, "build", "pyodide-" + web_bauen.PYODIDE)
        if not (web_bauen.lager_vollstaendig(lager) and os.path.isfile(os.path.join(web_bauen.QUELLE, "build", web_bauen.EIGENER_KERN[0]))):
            self.skipTest("Pyodide-Lager oder Archiv des eigenen Kerns fehlt (werkzeuge/bauen/pyodide_sqlite_bauen.sh, dann web_bauen.py)")
        with tempfile.TemporaryDirectory() as temp:
            kopie = os.path.join(temp, "lager")
            shutil.copytree(lager, kopie)
            alt = {}
            for name in web_bauen.EIGENE_DATEIEN:
                inhalt = ("offiziell " + name).encode()
                with open(os.path.join(kopie, name), "wb") as f:
                    f.write(inhalt)
                alt[name] = web_bauen._summe(inhalt)
            with mock.patch.dict(web_bauen.OFFIZIELLER_KERN, alt), mock.patch.object(web_bauen, "_laden", side_effect=AssertionError("kein Netz")):
                dateien = web_bauen.pyodide_holen(kopie)
            self.assertEqual({n: web_bauen._summe(dateien[n]) for n in web_bauen.EIGENE_DATEIEN}, {n: web_bauen.KERN_SUMMEN[n] for n in web_bauen.EIGENE_DATEIEN})

    def test_lager_mit_frueherem_eigenem_kern_stellt_sich_um(self):
        """10.12.2026 (SQLite 3.55.0): Ein Lager mit dem Kern des vorigen eigenen Baus (Summen aus FRUEHERER_EIGENER_KERN) bricht den Bau
        nicht ab, pyodide_holen tauscht die Dateien gegen den neuen eigenen Kern; sonst bräche jeder Web-Bau mit altem Lager nach dem Anheben ab."""
        neu = {name: ("neu " + name).encode() for name in web_bauen.EIGENE_DATEIEN}
        puffer = io.BytesIO()
        with tarfile.open(fileobj=puffer, mode="w:bz2") as a:
            for name, inhalt in neu.items():
                info = tarfile.TarInfo(name)
                info.size = len(inhalt)
                a.addfile(info, io.BytesIO(inhalt))
        archiv = puffer.getvalue()
        sperre = b'{"info": {}, "packages": {}}'
        with tempfile.TemporaryDirectory() as lager:
            alt = {}
            for name in web_bauen.EIGENE_DATEIEN:
                inhalt = ("alt " + name).encode()
                with open(os.path.join(lager, name), "wb") as f:
                    f.write(inhalt)
                alt[name] = web_bauen._summe(inhalt)
            with open(os.path.join(lager, "pyodide-lock.json"), "wb") as f:
                f.write(sperre)
            pfad = os.path.join(lager, "kern.tar.bz2")
            with open(pfad, "wb") as f:
                f.write(archiv)
            summen = {**{n: web_bauen._summe(i) for n, i in neu.items()}, "pyodide-lock.json": web_bauen._summe(sperre)}
            with mock.patch.dict(os.environ, {web_bauen.EIGENER_KERN_ORT: pfad}), \
                    mock.patch.object(web_bauen, "EIGENER_KERN", ("kern.tar.bz2", web_bauen._summe(archiv))), \
                    mock.patch.object(web_bauen, "KERN_SUMMEN", summen), mock.patch.object(web_bauen, "PAKETE", {}), \
                    mock.patch.dict(web_bauen.FRUEHERER_EIGENER_KERN, alt, clear=True), \
                    mock.patch.object(web_bauen, "_laden", side_effect=AssertionError("kein Netz")):
                dateien = web_bauen.pyodide_holen(lager)
        self.assertEqual({n: dateien[n] for n in web_bauen.EIGENE_DATEIEN}, neu)

    def test_frueherer_eigener_kern_ist_nicht_der_jetzige(self):
        """Die Summen des vorigen Baus dürfen nie die geltenden sein, sonst würde ein gültiges Lager bei jedem Bau neu ausgepackt."""
        self.assertEqual(set(web_bauen.FRUEHERER_EIGENER_KERN), set(web_bauen.EIGENE_DATEIEN))
        for name, summe in web_bauen.FRUEHERER_EIGENER_KERN.items():
            self.assertRegex(summe, r"^[0-9a-f]{64}$")
            self.assertNotEqual(summe, web_bauen.KERN_SUMMEN[name])

    def test_pruefwerkzeug_wartet_auf_die_sicherungskarte(self):
        """Die verschlüsselte Sicherung kommt erst nach zwei Anfragen an den Rechenkern; die Prüfung las den Text früher (2 von 4 Läufen rot, 22.11.2026).
        Seit U4 (10.12.2026) ein Teil der Karte „Sichern“: gewartet wird auf ihre Meldungszeile #hs-meldung."""
        wurzel = os.path.join(HIER, "..")
        werkzeug = lesen("werkzeuge/pruefen/pruef_webapp.mjs", wurzel)
        self.assertIn('await laden("sicherung");\n  await warteAuf("#hs-meldung");', werkzeug.replace("\r\n", "\n"))

    def test_pruefwerkzeug_schaltet_den_monatsnachweis_ein(self):
        """Monatsnachweis ab Werk nur bei „Nur Büro“ (16.12.2026): Ohne das Modul landete der Aufruf der Seite still auf der Übersicht.
        Nach dem Wiederherstellen schaltet der Lauf das Modul ein und prüft es, damit die Seite Monatsnachweis geprüft bleibt."""
        werkzeug = lesen("werkzeuge/pruefen/pruef_webapp.mjs", os.path.join(HIER, ".."))
        mit_daten = werkzeug.split("async function mitDaten()")[1].split("\n}\n")[0]
        self.assertIn('filter(m => m !== "monatsnachweis")', mit_daten)
        self.assertIn('pruefe("Monatsnachweis eingeschaltet"', mit_daten)
        self.assertLess(mit_daten.index("Monatsnachweis eingeschaltet"), mit_daten.index('await laden("start")'))

    def test_nur_ein_fenster_arbeitet_mit_den_daten(self):
        self.assertIn('navigator.locks.request("zeiterfassung-daten", { ifAvailable: true }', lesen("start.js", self.ANBINDUNG))
        self.assertIn('try { await dateisystemSichern(false); } catch (e)', lesen("kern.js", self.ANBINDUNG))   # voller Speicher: tests/test_fehlerzust_debug.py


class BrowserOberflaeche(unittest.TestCase):
    """Was die Oberfläche in der eigenständigen Web-App anders zeigt (PLATTFORM „browser“)."""

    def test_sicherung_als_datei_und_erinnerung(self):
        js = lesen("app.js")
        self.assertIn('href="api/handysicherung/datei/${encodeURIComponent(s.sicherungen[0].name)}"', js)
        self.assertIn("|zsich)|api\\/sicherung|api\\/abgleich\\/datei)$/i", js)                                # die Datei geht durch denselben Weg wie alle Exporte (Teilen oder Herunterladen)
        self.assertIn('if (a && (a.id === "sich-dl" || a.id === "hs-dl")) handGesichert();', js)
        self.assertIn('if (methode !== "GET" && !pfad.startsWith("/abgleich")) syncBald();', js)    # nach jeder Änderung synchronisieren, nicht nur im Takt
        self.assertIn("BALD = setTimeout(syncNachAenderung, SYNC_BALD_MS);", js)
        self.assertIn("const SYNC_TAKT = 600000;", js)                               # alle 10 Minuten (Entscheidung des Entwicklers 20.12.2026, vorher 15), dazu nach jeder Änderung und beim Zurückkommen
        self.assertIn("const SEITE_TAKT = 90000;", js)                                    # sichtbar: nur Datenstand bzw. Liste der Ablage (seit 16.12.2026, vorher 120 s)
        self.assertIn('beimSichtwechsel(() => beimZurueckkommen());', js)   # Desktop, Android, Server: beim Zurückkommen synchronisieren
        self.assertNotIn("300000", js)
        self.assertIn("function appsLink()", js)                                         # Link zur Release-Seite in jeder Fassung (22.11.2026)
        self.assertIn("/releases/latest", js)
        self.assertIn("setInterval(seiteNeuPruefen, SEITE_TAKT);", js)              # jede offene Seite zeichnet nach einer Übernahme im Hintergrund neu
        self.assertIn('if (eingabeOffen()) {', js)                                            # aber nie mitten in einer Eingabe
        self.assertNotIn('autocomplete="new-password"', js)                              # sonst setzt Safari ein zufälliges „starkes Passwort“ ein
        felder = re.findall(r'<input type="password" id="((?:sync|hs)-pw\d?)" autocomplete="([^"]+)">', js)
        self.assertEqual(len(felder), 11)                                                 # seit Runde 2.6 dazu #sync-pw1/#sync-pw2 der geführten Synchronisierung; seit U4 ohne #hs-pw4; seit 16.12.2026 #sync-pw in Schritt 4
        self.assertIn('<input type="password" id="wh-pw" class="wh-pw" autocomplete="current-password" hidden>', js)   # U4: Passwort der .zsich in der einen Dateiwahl
        self.assertEqual({a for _, a in felder}, {"current-password"})                    # Passwort-Manager bietet gespeicherte Passwörter an, oder die Person tippt selbst
        # „In Kalender übernehmen“: dieselbe .ics zum Anzeigen, vorbei am Teilen-Menü (der Link endet nicht auf .ics)
        self.assertIn('const ANSEHEN = "?ansehen=1";', js)
        self.assertIn('<a class="btn prim" id="pl-kal" href="#">In Kalender übernehmen</a>', js)
        self.assertIn("[`${nj} in Kalender übernehmen`, `api/kalender/${nj}.ics${ANSEHEN}`]", js)                              # sonst setzt Safari ein zufälliges „starkes Passwort“ ein, das die Person nicht kennt
        self.assertNotIn("SICHERN_NACH_TAGEN", js)                                       # Grenze nur aus der Regel (zutunSicherungTage), wie „Zu tun“
        self.assertIn("Deine Daten liegen nur auf diesem Gerät", js)
        self.assertIn('speicher.l("ho_speicher_fest", "")', js)
        self.assertIn('api("POST", "/handysicherung/wiederherstellen", {bestaetigt: true, daten, passwort})', js)   # daten aus dateiVorpruefen (Prüfung vor der Rückfrage)

    def test_sync_im_browser_ueber_dateien(self):
        js = lesen("app.js")
        self.assertIn('const MIT_SYNC = ["desktop", "android", "browser", "server"];', js)
        self.assertIn('<a class="btn" href="api/abgleich/datei">Meine Sync-Datei speichern</a>', js)
        self.assertIn('api("POST", "/abgleich/einlesen"', js.replace("syncSenden(", "api("))
        self.assertIn("if (MIT_SYNC.includes(PLATTFORM)) syncStart();", js)
        self.assertIn("window.nachher = () => { syncKarte(); };", js)

    def test_hilfe_nennt_die_datenschutz_aussage(self):
        js = lesen("app.js")
        self.assertIn('  web_ohne_server: {titel: "Web-App ohne Server (iPhone, iPad, Browser)"', js)
        self.assertIn("Ihre Programmdateien kommen beim ersten Start und bei einer neuen Version von dieser Adresse", js)   # Datenschutz-Aussage der Hilfe
        self.assertIn("Zum Home-Bildschirm", alle_skripte())


class MonatUndExport(unittest.TestCase):
    """Monatsseite und Export-Schalter (Auftrag 16.11.2026)."""

    def test_jahresprognose_im_monat_nur_aufgeklappt(self):
        js = lesen("app.js")
        monat = block(js, "async function seiteMonat()")
        self.assertNotIn("${jahresPrognoseHtml(m.jahr_prognose)}", monat)               # nicht mehr offen in der Karte
        self.assertIn("jahresPrognoseAufklapp(jp, qa)", block(lesen("app.js"), "function monatLive("))   # aus der Karte des Dienstes, sonst m.jahr_prognose (Auftrag 14.12.2026)
        self.assertIn('<details class="jp-auf"${jpOffen ? " open" : ""}>', js)          # bleibt nach dem Neuzeichnen offen
        self.assertIn("<summary>", js)
        stil = lesen("style.css")
        self.assertIn(":is(details.jp-auf,details.auf,details.faq) summary::after", stil)   # ein Pfeil für alle Aufklapper (Einheitlichkeit P1)

    def test_teilen_schalter_am_rechner_frei(self):
        js = lesen("app.js")
        self.assertIn("return amHandy() && (navigator.standalone === true", js)         # nur die Handy-App vom Home-Bildschirm erzwingt das Teilen-Menü
        self.assertLess(js.index("const amHandy = "), js.index("function alsApp()"))

    def test_woche_nur_mit_der_woche(self):
        """Auftrag vom 26.11.2026: Die Seite Woche zeigt nur, was zur Woche gehört. Weg sind die Karte „Heute“, „Saldo bis heute/Wochenende“
        und die Karten Gleitzeit-Konto und Freizeitkonto; es bleiben Balken, Ist, Soll und Saldo der ganzen Woche, Verlauf und Tage."""
        js = lesen("app.js")
        woche = block(js, "async function seiteWoche()") + block(js, "function wocheKarteHtml(w)")   # Karte seit 29.11.2026 eigener Baustein (zählt die laufende Uhr mit)
        for weg in ("tagKarteHtml", "kontoKarte(", "Saldo bis", "konto_anfang", "freizeit_konto", "gitter paar"):
            self.assertNotIn(weg, woche)
        for bleibt in ('id="woche-karte"', "wochenzielHtml(w.wochenziel, w.heute_in_woche)", "Soll der ganzen Woche", "Saldo der ganzen Woche", "${verlauf}", "${zeilen}"):
            self.assertIn(bleibt, woche)
        self.assertLess(woche.index("${zeilen}"), woche.index("${verlauf}"))   # UX-Prüfung 05.12.2026: Tage vor dem Verlauf

    def test_kachel_freizeit_fuehrt_zum_konto(self):
        """Seit 26.11.2026 hat die Seite Woche keine Karte Freizeitkonto mehr; seit 29.11.2026 führt die Kachel der Übersicht zur Karte Freizeitkonto
        unter Abwesenheit › Sondertage (Stand und Listen), den Stand legt man weiter unter Einstellungen › Person fest."""
        kachel = re.search(r'freizeit: kachel\("Freizeitkonto".*', lesen("app.js")).group(0)
        self.assertIn('FREIZEIT_TEXT, "sondertage", ', kachel)

    def test_abschnitt_arten_gleich_in_server_und_oberflaeche(self):
        from kern import regeln
        js = lesen("app.js")
        zeile = js[js.index("const ABSCHNITT_ART = {"):]
        zeile = zeile[:zeile.index("};")]
        self.assertEqual(tuple(re.findall(r"(\w+): \"", zeile)), regeln.ABSCHNITT_ARTEN)
        for art in ("teilzeit", "altersteilzeit", "altersteilzeit_frei", "pflegezeit", "sonderurlaub", "mutterschutz"):
            self.assertIn(art, regeln.ABSCHNITT_ARTEN)
        self.assertIn("ABSCHNITT_OHNE_STUNDEN.includes(", js)                                         # Arten mit 0 h setzen die Wochenstunden selbst auf 0

    def test_tagesarten_gleich_in_kern_und_oberflaeche(self):
        """Design-Prüfung 19.11.2026: Chip „undefined“ (Kontrast 1,04) bei Sonderurlaub. Jede Art des Kerns hat Namen, Modul-Schalter und Chip-Farbe."""
        from kern import regeln
        js = lesen("app.js")
        arten = js[js.index("const ARTEN = {"):]
        arten = arten[:arten.index("};")]
        self.assertEqual(set(re.findall(r"(\w+): \"", arten)), set(regeln.ARTEN) - {""})
        css = "".join(lesen(s) for s in stile())
        for art in set(regeln.ARTEN) - {""}:
            with self.subTest(art=art):
                self.assertRegex(css, rf"\.chip\.a-{art}\b[^{{]*\{{background:")
                self.assertRegex(css, rf"i\.p\.a-{art}\b[^{{]*\{{background:")
        modul = js[js.index("const ART_MODUL = {"):]
        modul = modul[:modul.index("};")]
        for art, mod in ((regeln.SONDERURLAUB, "sonderurlaub"), (regeln.KIND_KRANK, "kind_krank")):
            self.assertIn(f'{art}: "{mod}"', modul)                                           # abgeschaltetes Modul: Art nicht wählbar
        self.assertNotIn("const ABWESEND", js)                                                # Runde 2.4: „Soll“ nur bei soll_konto_min > 0 (Kern), keine eigene Liste

    def test_spielraum_antwort_zuerst_mit_hilfe(self):
        js = lesen("app.js")
        karte = block(js, "function restKarte(b")
        self.assertLess(karte.index("Noch möglich"), karte.index("So wird gerechnet"))                 # die Antwort steht oben, der Rechenweg eingeklappt darunter
        self.assertIn('<details class="auf">', karte)
        self.assertIn("hilfe(", karte)
        self.assertIn('popovertarget="h-${id}"', js)                                                  # Erklärung als Popup (ohne eigenes Skript)
        self.assertIn(".hilfe-pop", lesen("style.css"))

    def test_prognose_varianten_in_einer_zeile_wenn_platz(self):
        stil = lesen("style.css")
        self.assertIn(".prognose>div{flex:1;min-width:0;container-type:inline-size}", stil)
        self.assertIn("@container (min-width:540px){.varianten,body[data-design] .varianten{grid-template-columns:repeat(6,1fr)}}", stil)

    def test_jahresuebersicht_ring_fuellt_die_karte(self):
        stil = lesen("style.css")
        self.assertIn("body[data-design=web] .jahr-karte{container-type:inline-size}", stil)                # Runde 2.5: eine Karte statt zwei
        self.assertIn("body[data-design=web] .hero .ring{--ring:220}", stil)                                         # 220 px bei normaler Schrift, wächst mit ihr (Plan 09.12.2026, D16)

    def test_uebersicht_woche_und_urlaub_ohne_doppelte_werte(self):
        """Seit 24.11.2026 (Entscheidung des Entwicklers): Werte des Tages in „Heute“, der Woche in „Diese Woche“, das Konto allein in „Gleitzeit“."""
        start = lesen("seiten/start.js")
        gleitzeit, woche, tag = (block(start, f"function {n}(") for n in ("gleitzeitKachel", "wocheKachel", "heuteKachel"))
        for teil in ("gz-tag", "gz-kw", "Saldo bis heute"):
            self.assertNotIn(teil, gleitzeit)
        self.assertIn('istLive("gz-kw"', woche)
        self.assertIn('istLive("gz-tag"', tag)
        self.assertNotIn("gz-tag", woche)
        urlaub = block(start, "function urlaubKachel(")
        self.assertIn("übrig`", urlaub)
        self.assertIn("`Gleittage ${u.gleittage_rest} von ${u.gleittage_max}`", urlaub)

    def test_jahreswahl_nur_auf_jahresseiten(self):
        js = lesen("app.js")
        self.assertNotIn("ho_jahr", js)                                                                  # nie ein gemerktes Jahr: die App startet immer heute
        self.assertIn('document.querySelector(".jahr").style.display = JAHRESSEITEN.includes(name) || arbeitszeit ? "" : "none";', js)   # dazu Einstellungen › Arbeitszeit
        export = block(js, "function seiteExport()")
        self.assertIn('${MONATE[em - 1]} ${ej}', export)
        self.assertIn('api("GET", "/zeitraeume")', export)                                               # Monat und Jahr nur dort wählbar, wo es Einträge gibt
        self.assertIn('"exportMonatWaehlen"', export)
        self.assertNotIn("Array.from({length: 8}", export)
        self.assertIn('"exportJahrWaehlen"', export)
        self.assertNotIn("${jahr}", export)                                                              # der Export hängt nicht an der Jahresauswahl oben

    def test_heute_bei_jeder_auswahl(self):
        js, html = lesen("app.js"), lesen("index.html")
        self.assertIn('<button id="j-heute" class="heute-knopf" type="button">Heute</button>', html)    # Jahresauswahl oben
        self.assertIn('<button id="zu-heute" class="rund leiste" type="button" aria-label="Zum heutigen Tag" title="Heute"', html)   # Symbolleiste oben, jede Seite; seit 29.11.2026 zur Seite Tag
        self.assertIn("const ziel = `#/tag/${zeitDatum}`;", block(js, "function zumHeutigenTag("))
        # Entscheidung 18.11.2026: „Monat“ über Menü, Tableiste oder Übersicht öffnet oben; zum heutigen Tag scrollt nur „Heute“ (Knopf oben, Knopf im Monat, Taste T); „Heute eintragen“ öffnet das Blatt für heute
        self.assertNotIn('window.scrollHeute = "sofort"', js)
        self.assertEqual(js.count("window.scrollHeute = true"), 2)                                    # zuHeute() und zeitHeute() (Runde 2.3); der Knopf oben öffnet seit 29.11.2026 den Tag
        self.assertIn('if (seite === "monat") window.scrollHeute = true;', block(js, "async function zeitHeute("))   # Bereich Zeit: nur der Monat scrollt zum Tag
        self.assertRegex(js.split("function zuHeute()")[1].split("\n}\n")[0], r'if \(seite === "monat" \|\| seite === ""\) \{\s*window\.scrollHeute = true;')   # nur der Monat liest das Zeichen
        for knopf in ("sync-symbol", "farb-knopf"):                                                    # Symbolleiste: Sync-Status und Hell/Dunkel (17.11.2026)
            self.assertIn(f'<button id="{knopf}" class="rund leiste" type="button"', html)
        self.assertIn('function syncSymbolTippen() { location.hash = "#/sync"; }', js)            # Wolke: zur Sync-Karte (seit 16.12.2026 immer, vorher nur bei Rot)
        self.assertNotIn('id="schnell"', html)                                                   # seit Plan 09.12.2026 (D15) stehen die Symbole im Kopf, nicht unter dem Logo
        self.assertIn('speicher.s("ho_farbe", istDunkel() ? "hell" : "dunkel")', js)
        stil = re.sub(r"\s+", "", lesen("style.css"))
        self.assertIn("#sync-symbol.sync-laeuftsvg{animation:none", stil[stil.index("@media(prefers-reduced-motion:reduce){"):])   # im Block für reduzierte Bewegung
        self.assertIn('kl("exportHeute", feld)', next(z for z in js.splitlines() if z.startswith("const exportAuswahl =")))   # Runde 2.6: je Export-Karte ein „Heute“ (Baustein auswahlHeute seit 25.11.2026)
        for seite in ("async function seiteMonat()", "async function seiteWoche()", "async function seiteHoRest()"):
            teil = js[js.index(seite):]
            self.assertIn("${kopfHtml(", teil[:teil.index("\n}\n")], seite)                       # Kopf mit „Heute“ (Baustein seit 25.11.2026)
        self.assertIn('${kl(a.heute)}${a.kuerzel ? ` title="Zu heute springen (${a.kuerzel})" aria-keyshortcuts="${a.kuerzel}"` : ""}>Heute</button>', js)   # U14: Kürzel nur in title und aria-keyshortcuts

    def test_werkseinstellungen_knopf(self):
        js = lesen("app.js")
        self.assertIn('<button class="gef" ${kl("werkseinstellungen")}>Alles zurücksetzen</button>', js)
        self.assertIn('api("POST", "/werkseinstellungen", {bestaetigt: true})', js)
        self.assertIn("if (!(await frage(", js[js.index("async function werkseinstellungen()"):][:200])     # nie ohne Rückfrage

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_werkseinstellungen_leeren_auch_die_keks_eintraege(self):
        """01.12.2026: Die Web-App merkt Demo und Akzentfarbe ohne Cookie unter EIGEN + "keks_ho_…" (einstellungKeks); „Alles zurücksetzen“
        löscht sie mit den übrigen ho_-Einträgen dieser Seite. Einträge einer anderen Seite (anderes EIGEN) und fremde Namen bleiben."""
        js = lesen("app.js")
        attrappen = """
const EIGEN = "/app/", ablage = {};
for (const k of ["/app/ho_farbe", "/app/keks_ho_demo", "/app/keks_ho_akzent_hex", "/andere/keks_ho_demo", "/app/fremd", "ho_farbe"]) ablage[k] = "1";
Object.defineProperty(ablage, "removeItem", {value: k => { delete ablage[k]; }});
const localStorage = ablage, location = {}, WERK_TEXT = "", WERK_ANDERE = "";
const frage = async () => true, api = async () => ({}), $ = () => ({}), seitenCacheLeeren = () => {}, nachDemLaden = () => {}, weg = () => "", meldung = t => t;"""
        prog = "\n".join([attrappen, js_auszug(js, "KEKS_SPEICHER"), js_auszug(js, "werkseinstellungen"),
                          "werkseinstellungen().then(() => console.log(JSON.stringify(Object.keys(ablage).sort())));"])
        aus = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertEqual(aus, ["/andere/keks_ho_demo", "/app/fremd", "ho_farbe"])


    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_tage_mit_komma_und_einzahl(self):
        """Runde 0c, Fund Phase 0: „2.5 Tage“ stand mit Punkt da, die Krank-Kachel zeigte „1 Tage“."""
        aus = js_ausfuehren((), "", '[tage(2.5), tage(1), tage(0), tage(0.5), anzahl(1, "Woche", "Wochen"), anzahl(7, "Woche", "Wochen")]')
        self.assertEqual(aus, ["2,5 Tage", "1 Tag", "0 Tage", "0,5 Tage", "1 Woche", "7 Wochen"])

    def test_ein_helfer_fuer_tag_und_tage(self):
        """Einzahl, Mehrzahl und Dezimalkomma kommen überall aus komma(), anzahl() und tage(), nicht aus eigenen Regeln je Stelle."""
        js = lesen("app.js")
        self.assertFalse('? "Tag" : "Tage"' in js)                                                      # keine eigene Mehrzahl-Regel mehr je Stelle
        self.assertEqual(re.findall(r"\n\s+const (tage|komma) = n", js), [])                         # nur die Helfer oben in der Datei
        for alt in ("${kr.kranktage} Tage", "Wiederhergestellt: ${r.tage} Tage", "${k.tage} Tage", "${u.uebertrag_auto} Tage", "${x.wochenstunden} h",
                    'String(u.rest).replace(".", ",")', 'v.schon === 1 ? "Tag ist"', "${w.gleittage_max} Gleittage", '"1 Gerät"'):
            self.assertFalse(alt in js, alt)
        self.assertEqual(js.count('replace(".", ",")'), 1)                                             # nur in komma()

    PROGNOSE = {"jahr": 2026, "status": "sicher", "quote_ende": "44,62 %", "reserve": "46:00", "reserve_tage": 5, "noetig": "00:00", "noetig_tage": 0,
                "noetig_je_woche": 0, "restwochen": 7, "rate": 2.5, "rate_auto": 2.5, "rate_hand": False, "auto_quote": "44,62 %", "auto_rot": False,
                "auto_buero_tage": 8, "ohne_daten": False, "ende_offen": False, "buero_reicht_nicht": False,
                "varianten": [{"rate": r, "quote": f"{80 - 8 * r},00 %", "rot": False} for r in range(6)]}

    def jahres_prognose(self, **anders):
        """Die Jahres-Prognose als HTML, mit node aus app.js gezeichnet."""
        p = {**self.PROGNOSE, **anders}
        return js_ausfuehren(("bueroWahlHtml", "jahresPrognoseHtml"), "const KONFIG = {ho_grenze: 80};", f"jahresPrognoseHtml({json.dumps(p)})")

    @staticmethod
    def gewaehlt(html: str) -> list:
        """Beschriftungen der markierten Kacheln und Knöpfe."""
        return re.findall(r'class="[^"]*\bgew\b[^"]*"[^>]*>(?:<b>[^<]*</b><small>)?([^<]*)', html)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_jahresprognose_automatisch_mit_komma(self):
        """R7: Knopf und Annahme nennen dieselbe Zahl mit Komma; bei 2,5 passt keine Kachel, markiert ist nur „Automatisch“."""
        html = self.jahres_prognose()
        self.assertIn("Automatisch (2,5 Tage Büro, nach deinem Jahr)", html)
        self.assertIn("Annahme: 7 Wochen Rest, 2,5 Tage Büro pro Woche (automatisch)", html)
        self.assertEqual(self.gewaehlt(html), ["Automatisch (2,5 Tage Büro, nach deinem Jahr)"])
        self.assertIn("1 Woche Rest", self.jahres_prognose(restwochen=1))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_jahresprognose_markiert_die_kachel_der_rate(self):
        """Markiert ist die Kachel, die genau die angezeigte Rechnung ist: von Hand gewählt, oder bei Automatisch mit ganzer Zahl (gleiche Quote)."""
        self.assertEqual(self.gewaehlt(self.jahres_prognose(rate=2, rate_auto=2)), ["2 Tage", "Automatisch (2 Tage Büro, nach deinem Jahr)"])
        hand = self.jahres_prognose(rate=3, rate_hand=True)
        self.assertEqual(self.gewaehlt(hand), ["3 Tage"])
        self.assertIn("Automatisch (2,5 Tage Büro, nach deinem Jahr)", hand)                          # der Knopf nennt weiter die Zahl von Automatisch
        self.assertIn("3 Tage Büro pro Woche, Rest", hand)

    # Rechenprobe bericht.hochrechnung: November 2031, 1. bis 26.11. nur HO, heute 27.11. Auch Büro an beiden Rest-Tagen hält die Grenze nicht.
    UEBER = {"jahr": 2031, "status": "ueber", "quote_ende": "100,00 %", "reserve": "32:00", "reserve_tage": 4, "noetig": "16:00", "noetig_tage": 2,
             "noetig_je_woche": 2.0, "restwochen": 1, "rate": 0, "rate_auto": 0, "rate_hand": False, "auto_quote": "100,00 %", "auto_rot": True,
             "auto_buero_tage": 0, "ohne_daten": False, "ende_offen": False, "buero_reicht_nicht": True,
             "varianten": [{"rate": r, "quote": q, "rot": True} for r, q in enumerate(("100,00 %", "95,00 %", "90,00 %", "90,00 %", "90,00 %", "90,00 %"))]}

    def monats_prognose(self, **anders):
        """Der Prognose-Kasten des Monats als HTML, mit node aus app.js gezeichnet."""
        p = {**self.PROGNOSE, **anders}
        return js_ausfuehren(("prognoseHtml",), "const KONFIG = {ho_grenze: 80};", f"prognoseHtml({json.dumps(p)})")

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_monatsprognose_liest_die_neuen_felder(self):
        """R7: Der Monat zeigt monat_prognose; „Bei diesem Tempo“ ist auto_quote, auch wenn eine Zahl von Hand gewählt ist."""
        js = lesen("app.js")
        self.assertIn("prognoseHtml(mp, qa)", js)                                                     # mp: Karte des Dienstes oder m.monat_prognose (Auftrag 14.12.2026)
        self.assertFalse("m.prognose" in js)
        html = self.monats_prognose(rate=0, rate_hand=True, quote_ende="80,00 %", auto_quote="72,50 %", auto_rot=True)
        self.assertIn('Bei diesem Tempo: <b class="rot">72,50 %</b>', html)
        self.assertIn("Alle restlichen Tage im Homeoffice wären möglich (dann 80,00 %).", html)    # varianten[0]: alles Restliche HO
        noetig = self.monats_prognose(status="ueber", noetig="16:00", noetig_tage=2)
        self.assertIn("mindestens <b>16:00 Std.</b>", noetig)
        self.assertIn("(etwa 2 Tage)", noetig)
        self.assertIn("(etwa 1 Tag)", self.monats_prognose(status="knapp", noetig="04:00", noetig_tage=1))
        for alt in ("tempo_quote", "tempo_rot", "dst_noetig", "nur_ho_quote"):
            self.assertFalse(alt in js, alt)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_prognose_nicht_mehr_ausgleichbar(self):
        """Fund Runde 0c: Reicht auch Büro an allen Rest-Tagen nicht (buero_reicht_nicht), verlangt keine Stelle mehr Büro-Zeit, die nicht reicht."""
        monat = self.monats_prognose(**self.UEBER)
        self.assertIn("Schon jetzt zu viel Homeoffice. Auch mit Büro an allen restlichen Tagen bleibt es über 80 % (dann 90,00 %).", monat)
        self.assertNotIn("Damit es unter", monat)
        jahr = js_ausfuehren(("bueroWahlHtml", "jahresPrognoseHtml"), "const KONFIG = {ho_grenze: 80};", f"jahresPrognoseHtml({json.dumps(self.UEBER)})")
        self.assertIn("zu viel HO. Auch mit Büro an allen restlichen Tagen bleibt es über 80 % (dann 90,00 %).", jahr)
        self.assertNotIn("Es fehlen noch", jahr)
        self.assertIn("Es fehlen noch mindestens 2 Tage Büro", js_ausfuehren(("bueroWahlHtml", "jahresPrognoseHtml"), "const KONFIG = {ho_grenze: 80};",
                      f"jahresPrognoseHtml({json.dumps({**self.PROGNOSE, 'status': 'ueber', 'noetig_tage': 2})})"))
        self.assertNotIn("Jahres-Prognose über ${KONFIG.ho_grenze}", lesen("app.js"))   # Warnkarte der Übersicht entfällt (Auftrag 29.11.2026, Jahres-Ampel)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_buero_reicht_nicht_statt_letzter_kachel(self):
        """Strang Kern, R7-Haken: Ob Büro an allen Rest-Tagen noch reicht, sagt das Feld buero_reicht_nicht der Prognose. Die letzte Kachel
        (5 Büro-Tage je Woche) deckt bei 6 Arbeitstagen nicht alle Rest-Tage ab; Monat, Jahr, Spielraum und Übersicht lesen deshalb nur das Feld."""
        js = lesen("app.js")
        self.assertNotIn("varianten.at(-1).rot", js)
        self.assertEqual(len(re.findall(r"\b(?:jp|p)\.buero_reicht_nicht\b", js)), 3)              # Monat, Jahr, HO-Spielraum (die Warnkarte der Übersicht entfiel 29.11.2026)
        block = {"titel": "November 2031", "ueberschritten_min": 1920, "rot": True, "ueberschritten": "32:00", "ueber_tage": 4, "ueber_tage_std": "00:00",
                 "tag_laenge": "08:00", "quote": "100,00 %", "ist": "144:00", "geplant": "16:00", "gesamt": "160:00", "grenze80": "128:00", "ho": "144:00"}
        sechs_tage = {**self.UEBER, "varianten": [{**v, "rot": False} for v in self.UEBER["varianten"]]}      # letzte Kachel grün, es reicht trotzdem nicht
        fuenf_tage = {**self.UEBER, "buero_reicht_nicht": False}                                   # letzte Kachel rot, das Feld sagt: reicht noch
        for p, reicht_nicht in ((sechs_tage, True), (fuenf_tage, False)):
            with self.subTest(reicht_nicht=reicht_nicht):
                pruefen = self.assertIn if reicht_nicht else self.assertNotIn
                pruefen("Auch mit Büro an allen restlichen Tagen", self.monats_prognose(**p))
                pruefen("Auch mit Büro an allen restlichen Tagen", self.jahres_prognose(**p))
                pruefen("nicht mehr möglich", js_ausfuehren(SPIELRAUM_TEILE, "const KONFIG = {ho_grenze: 80, arbeitstage: 'Mo,Di,Mi,Do'}; const modulAn = n => n !== 'gleittage';",
                                                            f'restKarte({json.dumps(block)}, "m", {json.dumps(p)})'))

    def test_krank_status_vollstaendig(self):
        """Die Krank-Seite kennt jeden Status aus bericht.KRANK_STATUS (sonst TypeError beim Destrukturieren in seiteKrank)."""
        from kern import bericht
        js = lesen("app.js")
        status = re.search(r"async function seiteKrank\(\)[\s\S]*?const STATUS = \{(.*?)\};", js).group(1)
        for s in bericht.KRANK_STATUS:
            self.assertRegex(status, rf"\b{s}:")

    def test_kw_zeile_im_monat_aus_den_konto_feldern(self):
        """Strang Kern, Stufe a: Die KW-Zeile im Monat summiert nur soll_konto_min und saldo_konto_min der Tage (wie die Woche und das Gleitzeit-Konto),
        ohne eigene Liste abwesender Arten; sonst zeigen Monat und Woche verschiedene Salden (Gleittag, Krank im Dienst, Arbeit an freien Tagen)."""
        zu = block(lesen("app.js"), "function kwInhalt(")   # seit Auftrag 14.12.2026 mit den Minuten der laufenden Uhr (plus)
        self.assertIn('const soll = summe("soll_konto_min"), saldoKw = summe("saldo_konto_min") + plus, ist = soll + saldoKw;', zu)
        for alt in ("ABWESEND", "soll_zeit", "minuten(z.ho)"):
            self.assertNotIn(alt, zu)

    def test_hilfe_spielraum_passt_zu_automatisch(self):
        """Fund Runde 0c: Die Hilfe nennt 0 bis 5 Tage und „Automatisch“ (auch 2,5) und sagt, was im Monat eingeklappt steht."""
        self.assertIn("nimmst du eine feste Zahl Büro-Tage pro Woche an und siehst die Quote zum Jahresende.", lesen("app.js"))
        self.assertIn("Die Zahl ist 0 bis 5 oder „Automatisch“ nach dem Schnitt deiner gebuchten Wochen.", lesen("app.js"))   # Kurzfassung seit 23.11.2026
        self.assertNotIn("wählbaren Zahl ganzer Tage", lesen("app.js"))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_spielraum_nicht_mehr_ausgleichbar(self):
        """Fund Runde 0c: „noch nötig“ zeigt bei zu viel HO keine Büro-Zeit, die nicht reicht, und das „?“ sagt warum."""
        block = {"titel": "November 2031", "ueberschritten_min": 1920, "rot": True, "ueberschritten": "32:00", "ueber_tage": 4, "ueber_tage_std": "00:00",
                 "tag_laenge": "08:00", "quote": "100,00 %", "ist": "144:00", "geplant": "16:00", "gesamt": "160:00", "grenze80": "128:00", "ho": "144:00"}
        html = js_ausfuehren(SPIELRAUM_TEILE, "const KONFIG = {ho_grenze: 80, arbeitstage: 'Mo,Di,Mi,Do'}; const modulAn = n => n !== 'gleittage';", f'restKarte({json.dumps(block)}, "m", {json.dumps(self.UEBER)})')
        self.assertIn('<b class="rot">nicht mehr möglich</b>', html)
        self.assertIn("Auch mit Büro an allen restlichen Tagen bleibt die Quote über 80 %.", html)
        self.assertNotIn("16:00 · 2 Tage", html)
        self.assertIn("Soll-Tage sind deine Arbeitstage (Mo, Di, Mi, Do,", html)      # Auftrag 22.11.2026: eigene Arbeitstage statt fest Mo–Fr
        self.assertNotIn("Gleittage", html.split("Soll-Tage sind")[1])
        ohne = js_ausfuehren(SPIELRAUM_TEILE, "const KONFIG = {ho_grenze: 80, arbeitstage: 'Mo'}; const modulAn = n => !['urlaub', 'krank'].includes(n);",
                             f'restKarte({json.dumps(block)}, "m", {json.dumps(self.UEBER)})').split("Soll-Tage sind")[1]
        self.assertNotIn("Urlaub", ohne)                                       # Gegenprüfung 22.11.2026: Urlaub und Krank nur mit ihrem Modul
        self.assertNotIn("Krank", ohne)
        self.assertIn("ohne Feiertage, freie Tage und Gleittage, im Stundenumfang", ohne)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_spielraum_liest_die_prognose_des_zeitraums(self):
        """R7: HO-Spielraum bekommt monat_prognose bzw. jahr_prognose; die Blöcke tragen keine eigene Prognose mehr."""
        js = lesen("app.js")
        self.assertIn('restKarte(r.monat_block, "m", r.monat_prognose, false, qa)}${restKarte(r.jahr_block, "j", r.jahr_prognose, true, qa)}', js)
        self.assertFalse("b.prognose" in js)
        block = {"titel": "Jahr 2026", "ueberschritten_min": 0, "rot": False, "rest": "46:00", "rest_tage": 5, "rest_tage_std": "06:00", "tag_laenge": "08:00",
                 "quote": "60,00 %", "ist": "1:00", "geplant": "2:00", "gesamt": "3:00", "grenze80": "2:24", "ho": "0:36"}
        p = {**self.PROGNOSE, "rate": 1, "rate_hand": True, "auto_quote": "44,62 %", "noetig": "16:00", "noetig_tage": 2}
        html = js_ausfuehren(SPIELRAUM_TEILE, "const KONFIG = {ho_grenze: 80, arbeitstage: 'Mo,Di,Mi,Do'}; const modulAn = n => n !== 'gleittage';", f'restKarte({json.dumps(block)}, "j", {json.dumps(p)})')
        self.assertRegex(html, r'(?s)Bei diesem Tempo.*?<b class="">44,62 %</b>')
        self.assertIn('<b class="">16:00 · 2 Tage</b>', html)
        self.assertRegex(html, r'(?s)Wenn alles Restliche HO wäre.*?<b class="">80,00 %</b>')
        self.assertIn("5 Tage und 06:00 Std.", html)
        self.assertNotIn("so aufteilst wie bisher", html)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_spielraum_karten_mit_quote_ring(self):
        """Auftrag 26.11.2026: Monat- und Jahreskarte des HO-Spielraums zeigen oben den Quote-Ring der Seite Monat (gemeinsamer Kopf quoteKopfHtml),
        rot nach b.rot, mit der Grenz-Marke; der Titel steht neben dem Ring, die doppelte Zeile „HO-Quote bisher“ fällt weg, ihr „?“ bleibt im Kopf."""
        self.assertIn("quoteKopfHtml(", js_auszug(lesen("app.js"), "restKarte"))
        vorab = "const KONFIG = {ho_grenze: 80, arbeitstage: 'Mo,Di,Mi,Do,Fr'}; const modulAn = n => true;"
        for titel, id_, rot in (("November 2026", "m", True), ("Jahr 2026 – Ist", "j", False)):
            with self.subTest(titel=titel):
                block = {"titel": titel, "ueberschritten_min": 0, "rot": rot, "rest": "46:00", "rest_tage": 5, "rest_tage_std": "06:00", "tag_laenge": "08:00",
                         "quote": "80,64 %", "quote_zahl": 0.8064, "ist": "100:00", "geplant": "2:00", "gesamt": "3:00", "grenze80": "2:24", "ho": "80:38", "dst": "19:22"}
                html = js_ausfuehren(SPIELRAUM_TEILE, vorab, f'restKarte({json.dumps(block)}, "{id_}", null)')
                kopf = html.split('<div class="spiel-kern')[0]
                self.assertIn(f'<div class="ring {"rot" if rot else ""}">', kopf)
                self.assertIn('class="m80"', kopf)
                self.assertIn("<b>80,64 %</b><small>HO-Quote</small>", kopf)
                self.assertIn("80:38 HO · 19:22 Büro<br>Gearbeitet 100:00", kopf)   # Werte wie auf Monat; „Gearbeitet“ = HO + Büro (Debugging 29.11.2026)
                self.assertIn(f'<span class="sr">Spielraum </span>{titel}</h2>', kopf)
                self.assertIn(f'popovertarget="h-{id_}-quote"', kopf)
                self.assertNotIn("HO-Quote bisher", html)
                self.assertEqual(html.count("<h2"), 1)
        ohne = js_ausfuehren(SPIELRAUM_TEILE, vorab.replace("ho_grenze: 80", "ho_grenze: 80, ho_modus: 'nur'"), f'restKarte({json.dumps(block)}, "j", null)')
        self.assertNotIn('class="ring', ohne)                                     # Ein-Ort-Modus: kein Ring, wie auf Monat und Jahr
        self.assertNotIn("Büro<br>", ohne)                                         # und keine Zeile HO · Büro, wie auf Monat

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_geplant_ohne_abgeschaltete_arten(self):
        """Fund Phase 0: „Geplant“ listete einen Gleittag, obwohl das Modul Gleittage aus ist. Die Nummer bleibt die der ganzen Liste (Löschen, Kalender)."""
        zeiten = [{"art": "gleittag", "titel": "Gleittag", "von": "2026-11-25", "bis": "2026-11-25", "tage": 1},
                  {"art": "urlaub", "titel": "Urlaub", "von": "2026-12-01", "bis": "2026-12-04", "tage": 4}]
        teile = ("de", "planDatum", "planBereich", "modulAn", "ART_MODUL", "artAn", "leerHtml", "planListe")
        liste = lambda aus, z: js_ausfuehren(teile, f"let KONFIG = {{module_aus: {json.dumps(aus)}}}; let planZeiten = {json.dumps(z)};", "planListe()")
        html = liste(["gleittage"], zeiten)
        self.assertNotIn("Gleittag", html)
        self.assertIn('data-i="1"', html)
        self.assertNotIn('data-i="0"', html)
        self.assertIn("Urlaub · 4 Tage", html)
        self.assertIn("Noch nichts geplant.", liste(["gleittage"], zeiten[:1]))
        self.assertIn("Gleittag · 1 Tag", liste([], zeiten))

    def test_hilfe_zur_prognose_nach_r7(self):
        """R7 Hilfe: Automatisch = Büro-Tage pro Woche wie bisher im Schnitt, kurze Wochen anteilig, „Bei diesem Tempo“ = Ergebnis von Automatisch."""
        text = alle_skripte()
        self.assertFalse("bisherigen Durchschnitt" in text)
        self.assertIn("Büro-Tage pro Woche", text)
        self.assertIn("anteilig", text)
        self.assertIn("Bei diesem Tempo", text)

class DesignStufen(unittest.TestCase):
    """Neu 2026-11: wenige feste Schriftgrößen und Rundungen, Lesebreite für Textseiten, Werte in Textfarbe."""
    SCHRIFT = {11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 28, 30, 34, 54}
    RUNDUNG = {3, 10, 12, 16, 20, 26, 30, 99, 999}

    def test_schriftgroessen_nur_feste_stufen(self):
        stil = lesen("style.css")
        groessen = {float(g) for angabe in re.findall(r"font-size:([^;}]+)", stil.replace(",1px)", ")")) for g in re.findall(r"([0-9.]+)px", angabe)}    # auch die Grenzen in clamp()   # 1px: Schritt von round(up, …, 1px), keine Schriftgröße
        self.assertEqual(groessen - self.SCHRIFT - {8.5}, set())                # 8,5 ist die Marke im Ring (SVG-Maß, kein Bildschirm-Pixel)

    def test_rundungen_nur_feste_stufen(self):
        rundungen = {int(r) for r in re.findall(r"border-radius:([0-9]+)px", lesen("style.css"))}
        self.assertEqual(rundungen - self.RUNDUNG, set())

    def test_textseiten_haben_lesebreite(self):
        self.assertIn("document.body.dataset.seite = name;", lesen("app.js"))
        stil = lesen("style.css")
        self.assertIn("--lesebreite:880px", stil)
        for seite in ("hilfe", "einstellungen", "export", "steuer"):
            self.assertIn(f"[data-seite={seite}]", stil)

    def test_werte_in_zeilen_in_textfarbe(self):
        self.assertIn(".zeile.gr b{font-size:var(--schrift-9);color:var(--tx);font-weight:600}", lesen("style.css"))


class KopfzeileAmHandy(unittest.TestCase):
    """17.11.2026: Bei 375 px war der Zeitraum der Woche abgeschnitten und der Monatsname endete mit Punkten."""

    def test_woche_nennt_das_jahr_nur_einmal(self):
        skript = lesen("app.js")
        self.assertIn("const zeitraumText = (von, bis) =>", skript)
        self.assertIn('<span class="kw-zeit">${zeitraumText(w.von, w.bis)}</span>', skript)

    def test_schmales_handy_kleinere_kopfschrift(self):
        stil = lesen("style.css")
        self.assertIn("@media (max-width:399px){body[data-design=handy] .kopf h2{font-size:var(--schrift-7)}body[data-design=handy] .kw-kopf .kw-zeit{font-size:var(--schrift-2)}}", stil)

    def test_ringkarten_der_uebersicht_oben_buendig(self):
        self.assertIn(".dash .kachel.quote .txt>.kachel-kopf{", lesen("style.css"))       # seit 25.11.2026 Quote-Kopf wie Seite Jahr: Ring links, Text daneben (K7b)
        self.assertNotIn("grid-row:span 2", lesen("seiten/start.css"))                   # seit Runde 2.2 neben Heute: sonst ließe „Zu tun“ darunter ein Loch


class RasterUndTippflaechen(unittest.TestCase):
    """17.11.2026, Messung bei 768 px und am Handy: leere Zelle neben „Krank“, Marke klebt an der Ist-Zeit, Monatsbalken nur 20 px breit."""

    def test_krank_kachel_fuellt_die_letzte_reihe(self):
        """Seit 23.11.2026 (Kacheln paarweise) füllt jede übrige Kachel ihre Reihe (flex-grow), nicht nur „Krank“."""
        self.assertIn(".dash>*{flex:1 1 100%", lesen("style.css"))

    def test_marke_im_monatskopf_in_eigener_zeile(self):
        self.assertIn(".hero .txt>span:first-of-type{display:block}", lesen("style.css"))

    def test_monatsbalken_ohne_luecke_zwischen_den_tippflaechen(self):
        stil = lesen("style.css")
        self.assertIn(".balken{gap:0}", stil)
        self.assertIn(".balken a{padding:0 3px}", stil)

    def test_monatskuerzel_bei_wenig_platz_nur_jedes_zweite(self):
        """25.11.2026, Design-Prüfung „eng“: Bei 360 px (Web) und 130 % Schrift standen die Kürzel unter 2 px auseinander („SepOktNovDez“).
        Unter der Schwelle (zwölf Kürzel je 2 em plus 2 px, in em: wächst mit der Schrift) wird jedes zweite Kürzel 0 px breit; den Monat nennt weiter das aria-label."""
        stil = lesen("style.css")
        self.assertIn(".balken{container-type:inline-size;font-size:var(--schrift-1)}", stil)
        self.assertIn(".balken a:nth-of-type(even) span{overflow:hidden;max-width:clamp(0px,(100cqw - 24em - 24px) * 1000,3em)}", stil)

    def test_kw1_weicht_bei_grosser_schrift_in_zweite_zeile(self):
        """25.11.2026, Design-Prüfung „eng“: Am Handy überlappte „KW 1“ (am linken Rand nach innen ausgerichtet) bei 130 % Schrift „KW 11“.
        Ab 14 px Achsenschrift rückt „KW 1“ in die zweite Zeile (dort stehen am Handy keine feinen Marken); bei 12 px verschiebt sich nichts."""
        self.assertIn("body[data-design=handy] .gz-verlauf .kw.erste text{transform:translateY(clamp(0px,(1em - 14px) * 100,13px))}", lesen("style.css"))
        self.assertIn('<g class="kw${m.grob ? " grob" : ""}${m.erste ? " erste" : ""}">', lesen("app.js"))


class MenueFuerTastaturUndScreenreader(unittest.TestCase):
    """17.11.2026: aktiver Menüpunkt nur farbig markiert, zwei namenlose Menüs, kein Sprung zum Inhalt."""

    def test_aktiver_punkt_traegt_aria_current(self):
        skript = lesen("app.js")
        self.assertIn('const aktiv = (a, an) => { a.classList.toggle("on", an); an ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"); };', skript)

    def test_menues_haben_namen(self):
        seite = lesen("index.html")
        self.assertIn('<nav id="seitennav" aria-label="Seiten"></nav>', seite)
        self.assertIn('<nav id="nav" aria-label="Hauptbereiche"></nav>', seite)

    def test_sprung_zum_inhalt(self):
        seite = lesen("index.html")
        self.assertRegex(seite, r'<body>\s*<button id="sprung" class="sprung" type="button">Zum Inhalt springen</button>')   # erstes Element der Seite
        self.assertIn('<main id="inhalt" tabindex="-1">', seite)                         # 30.11.2026: bis zur ersten Seite mit Ladeanzeige darin
        self.assertIn('$("#sprung").onclick = () => $("#inhalt").focus();', lesen("app.js"))
        self.assertIn(".sprung:focus{top:8px}", lesen("style.css"))


class KnopfRandImHellenDesign(unittest.TestCase):
    """17.11.2026: Im hellen Design waren Nebenknöpfe weiß auf weiß (Rand in der Linienfarbe der Glaskarten, also weiß)."""

    def test_eigener_rand_fuer_knoepfe(self):
        stil = lesen("style.css")
        self.assertIn("button,.btn{font:inherit;border:1px solid var(--knopf-rand,var(--line));", stil)
        self.assertIn("--line:rgba(17,19,24,.10);--knopf-rand:rgba(60,60,67,.3);", stil)                 # Runde 2.8 (design.md 2.1): Glasrand --rand, Linie und Knopfrand getrennt
        self.assertEqual(stil.count("--line:rgba(255,255,255,.10);--knopf-rand:rgba(255,255,255,.18);"), 1)   # dunkel (gewählt oder vom Gerät, ein Satz seit Plan 09.12.2026 D7)


class DemoZustandVorDerSeite(unittest.TestCase):
    """17.11.2026: Direkt auf „Darstellung“ geöffnet zeigte die App „Demo starten“, obwohl die Demo lief (Seite gebaut, bevor der Zustand da war)."""

    def test_erst_demo_zustand_dann_seite(self):
        skript = lesen("app.js")
        self.assertIn("try { if (demoLaden) await demoLaden; window.nachher = null; const html = await SEITEN[name](),", skript)
        self.assertNotIn("const html = await SEITEN[name](); if (demoLaden) await demoLaden;", skript)


class ZaehlerAmSchmalenHandy(unittest.TestCase):
    """17.11.2026: Urlaub, Erweitert bei 375 px: „Jahresanspruch“ (106 px) hatte neben dem Zähler nur 93 px und lag auf dessen Rand."""

    def test_zaehler_schmaler_unter_400(self):
        self.assertIn("@media (max-width:399px){.zeile .eingabe .stepper{width:124px}}", lesen("style.css"))
        # Design-Abschluss 30.11.2026: mit field-sizing wächst der Zähler mit der Zahl, 124 px bleiben die kleinste Breite
        self.assertIn("@supports (field-sizing:content){@media (max-width:399px){.zeile .eingabe .stepper{min-width:124px}}}", lesen("style.css"))


class HilfeNenntDieTastaturWege(unittest.TestCase):
    """Prüft, dass die Hilfe die Tastaturwege (Sprung und Blatt) nennt."""
    def test_sprung_und_blatt_stehen_in_der_hilfe(self):
        skript = alle_skripte()
        self.assertIn("zeigt oben links „Zum Inhalt springen“", skript)
        self.assertIn("bleibt <b>Tab</b> im Blatt", skript)


class GrenzMarkeAmHandy(unittest.TestCase):
    """17.11.2026, Meldung vom iPhone: „Über der 80-%-Grenze“ brach in zwei Zeilen um und stieß unten an den Prognose-Kasten."""

    def test_marke_kleiner_und_abstand_zur_prognose(self):
        stil = lesen("style.css")
        for regel in ("body[data-design=handy] .card>.hero+.prognose{margin-top:12px}", "@media (max-width:430px){.hero .txt .chip{font-size:var(--schrift-2)}}", "@media (max-width:399px){.hero{gap:10px 12px}}"):
            self.assertIn(regel, stil)


class WarnLinkTippbar(unittest.TestCase):
    """17.11.2026, gemessen im Zustand „über der Grenze“: Der Warn-Link der Übersicht war am Handy 21 px hoch."""

    def test_warnung_44_px_hoch(self):
        """Seit Auftrag 29.11.2026 hat die Übersicht keinen Warn-Link mehr (die Jahres-Ampel sagt es); die Regel ist mit ihm weg."""
        self.assertNotIn(".dash .warn{", lesen("style.css"))

    def test_pruefwerkzeug_kennt_den_roten_zustand(self):
        if not os.path.exists(os.path.join(HIER, "..", "werkzeuge/pruefen/pruef_seiten.mjs")):   # fehlt in der Weitergabe-Kopie
            self.skipTest("nur im Quellprojekt")
        self.assertIn("process.env.ROT", lesen("werkzeuge/pruefen/pruef_seiten.mjs", os.path.join(HIER, "..")))


class FarbschemaFuerDieGanzeSeite(unittest.TestCase):
    """17.11.2026: Rollbalken und Kalender-Auswahl des Browsers blieben im dunklen Design hell (Farbschema nur für select gesetzt)."""

    def test_farbschema_an_der_wurzel(self):
        stil = lesen("style.css")                                                                       # Runde 2.8: dunkel nur am Bildschirm, damit der Druck hell bleibt (design.md F-F0a)
        self.assertIn(":root{color-scheme:light;", stil)
        self.assertIn("@media screen{:root[data-theme=dark]{color-scheme:dark;", stil)


class BlattIstEinDialog(unittest.TestCase):
    """17.11.2026: Das Eingabeblatt hatte keine Dialog-Rolle, der Fokus blieb auf der Seite dahinter und Tab lief aus dem Blatt heraus."""

    def test_rolle_und_name(self):
        self.assertIn('<div class="inh" id="blatt-inh" role="dialog" aria-modal="true" tabindex="-1"></div>', lesen("index.html"))
        self.assertIn('inh.setAttribute("aria-label", inh.querySelector("h3")?.textContent || "Eingabe");', lesen("app.js"))

    def test_fokus_geht_ins_blatt_und_zurueck(self):
        skript = lesen("app.js")
        self.assertIn("blattVon = blattAusloeser();", skript)   # getippter Knopf oder fokussiertes Element (Funde 08.12.2026 Nr. 17)
        self.assertIn("blattGeklickt?.isConnected ? blattGeklickt : document.activeElement", skript)
        self.assertIn("inh.focus({preventScroll: true});", skript)
        self.assertIn("if (blattVon?.isConnected) blattVon.focus({preventScroll: true});", skript)

    def test_seite_dahinter_ist_gesperrt(self):
        self.assertIn('for (const k of document.body.children) if (!BLATT_FREI.includes(k.id)) k.inert = offen;', lesen("app.js"))


class DatenschutzSeite(unittest.TestCase):
    """Auftrag 23.11.2026: kurze Datenschutzerklärung für die Web-App auf GitHub Pages (mobil/web/datenschutz.html, nur im App-Repo unter docs/).
    Verlinkt nur dort: Fußzeile, Hilfe-Abschnitt Datenschutz, README des App-Repos."""
    ANBINDUNG = os.path.join(HIER, "..", "mobil", "web")
    LINK_ZIELE = {"https://github.com/davidsaluda/zeiterfassung-app/issues",
                  "https://docs.github.com/de/site-policy/privacy-policies/github-general-privacy-statement"}
    ADRESSE = "zeiterfassung.app" + "@" + "icloud.com"                 # Kontakt des Projekts (Entscheidung des Entwicklers 01.12.2026)

    def setUp(self):
        """Liest die Seite."""
        self.html = lesen("datenschutz.html", self.ANBINDUNG)

    def test_urheberzeile_oben(self):
        """Wie index.html: Urheberhinweis als Kommentar in den ersten Zeilen."""
        import urheber
        kopf = self.html.splitlines()[:3]
        self.assertTrue(any(urheber.HINWEIS in z and z.lstrip().startswith("<!--") for z in kopf))

    def test_fremde_adressen_nur_als_link_ziel(self):
        """Die Seite lädt nichts: kein Skript, keine Stil-Datei, kein Bild, keine Schrift. Adressen stehen nur in href eines Links."""
        for muster in ("<script", "<link", "src=", "url(", "@import", "@font-face", "<iframe", "<img"):
            self.assertNotIn(muster, self.html.lower(), muster)
        ziele = re.findall(r'<a href="(https?://[^"]+)"', self.html)
        self.assertEqual(set(ziele), self.LINK_ZIELE)
        self.assertEqual(len(re.findall(r"https?://", self.html)), len(ziele))       # jede Adresse ist ein Link-Ziel
        self.assertIn('<meta name="referrer" content="no-referrer">', self.html)
        self.assertIn("default-src 'none'", self.html)                                # Sicherheitsrichtlinie: von nirgends laden

    def text(self):
        """Sichtbarer Text der Seite, Leerraum zusammengefasst."""
        import html
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", self.html)))

    def absatz(self, titel):
        """Inhalt des Absatzes, der mit <b>titel:</b> beginnt."""
        treffer = re.search(r"<p><b>" + re.escape(titel) + r":</b>(.*?)</p>", self.html, re.S)
        self.assertIsNotNone(treffer, titel)
        return treffer[1]

    def test_inhalt(self):
        """Verantwortlich mit Namen und Kontakt per E-Mail (Projektadresse, Entscheidung des Entwicklers 01.12.2026), daneben Issues; Hoster, Speicher im
        Browser, Rechte, Stand. Kein Impressum (Entscheidung des Entwicklers 01.12.2026). Wortlaut nach dem Endtext vom 01.12.2026."""
        text = self.text()
        for teil in ("David Saluda", "Issue", "GitHub Pages", "IP-Adresse", "localStorage", "IndexedDB", "Service Worker", "Token", "Sicherung als Datei",
                     "Auskunft", "Löschung", "Stand: 06.12.2026", "USA", "Data Privacy Framework", "§ 25 Abs. 2 Nr. 2 TDDDG",
                     "Kurz gesagt", "GitHub, Inc.", "GitHub B.V.", "Standardvertragsklauseln", "alle 15 Minuten", "600.000 Runden", "AES-256-GCM",
                     "abgleich-….zsich; statt der Punkte steht dort eine zufällige Gerätekennung", "„Synchronisieren“", "„Gerät entfernt“",
                     "Einstellungen → Module und Profile → Alles zurücksetzen", "Art. 77", "Profiling", "nicht verpflichtet"):
            self.assertIn(teil, text, teil)
        self.assertEqual(set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", self.html)), {self.ADRESSE})   # nur die Projektadresse
        self.assertIn(f'<a href="mailto:{self.ADRESSE}">{self.ADRESSE}</a>', self.html)
        self.assertNotIn("Impressum", self.html)

    def test_keine_cookies(self):
        """Seit dem Umbau (Zweig opt-cookies) setzt die Web-App keine Cookies: kein Cookie-Abschnitt, nur die Aussage, dass es keine gibt."""
        text = self.text()
        self.assertIn("Die App selbst setzt keine Cookies.", text)
        self.assertEqual([h for h in re.findall(r"<h2>(.*?)</h2>", self.html) if "Cookie" in h], [])
        self.assertEqual(len(re.findall("Cookie", text)), 2)                                 # „Kurz gesagt“ und Abschnitt 3, beide verneint
        self.assertNotIn("/zeiterfassung-app/", text)

    def test_speicher_im_browser_nach_dem_code(self):
        """Gegen den Code geprüft (01.12.2026): Der lokale Speicher hält auch die zuletzt gezeigten Seiten (grundlage.js, ho_seite_…) samt Zeiten, eine
        laufende Pause (ho_pause) und das Fehlerprotokoll; die Gerätedatei gibt es ab dem ersten Start, Token und Schlüssel erst mit dem Synchronisieren."""
        lokal = self.absatz("Lokaler Speicher (localStorage)")
        for teil in ("zuletzt gezeigten Seiten", "Zeiten", "laufende Pause", "Fehler"):
            self.assertIn(teil, lokal, teil)
        self.assertNotIn("Keine Zeiten", lokal)
        self.assertIn("unter anderem", lokal)                                              # nicht alle Merker genannt (ho_gesichert, ho_appv …)
        einleitung = re.search(r"<h2>3\..*?</h2>\s*<p>(.*?)</p>", self.html, re.S)[1]
        self.assertNotIn("keine wird an GitHub", einleitung)                               # Einträge und Token gehen beim Synchronisieren an GitHub (4.)
        self.assertIn("unter 4. beschriebenen", einleitung)
        datenbank = self.absatz("Datenbank im Browser (IndexedDB)")
        self.assertIn("Gerätedatei", datenbank)
        self.assertIn("Sicherungen", datenbank)

    def test_issues_zuerst_dann_email(self):
        """Fragen zur App zuerst als Issue (öffentlich, über GitHub), Nicht-Öffentliches und Datenschutzrechte per E-Mail."""
        abschnitt1 = re.search(r"<h2>1\..*?</section>", self.html, re.S)[0]
        self.assertLess(abschnitt1.index("Issue"), abschnitt1.index("nicht öffentlich sein sollen"))
        self.assertIn("Issues sind öffentlich", abschnitt1)
        self.assertIn('<a href="https://github.com/davidsaluda/zeiterfassung-app/issues">', abschnitt1)

    def test_email_als_verarbeitung(self):
        """Prüfung 01.12.2026: Die E-Mail an die Projektadresse ist eine eigene Verarbeitung mit Zweck, Rechtsgrundlage, Empfänger (Apple, USA) und Dauer."""
        email = self.absatz("E-Mail")
        for teil in ("Schreibst du mir eine E-Mail", "Art. 6 Abs. 1 lit. f DSGVO", "berechtigtes Interesse", "Apple (iCloud)", "USA",
                     "spätestens drei Monate, nachdem deine Anfrage erledigt ist"):
            self.assertIn(teil, email, teil)

    def test_widerspruch_gesondert_mit_adressat(self):
        """Art. 21 Abs. 4 DSGVO: Hinweis auf das Widerspruchsrecht ausdrücklich und getrennt von den übrigen Rechten, mit Adressat (E-Mail, GitHub)."""
        absatz = self.absatz("Widerspruchsrecht (Art. 21 DSGVO)")
        self.assertIn("Art. 6 Abs. 1 lit. f DSGVO", absatz)
        self.assertIn("jederzeit widersprechen", absatz)
        self.assertIn(f'<a href="mailto:{self.ADRESSE}">{self.ADRESSE}</a>', absatz)
        self.assertIn("direkt an GitHub", absatz)
        liste = re.search(r"<p>Die DSGVO gibt dir.*?</p>", self.html, re.S)[0]
        self.assertNotIn("Widerspruch", liste)

    def test_widerruf_und_beschwerde(self):
        """Art. 7 Abs. 3 und Art. 77 DSGVO je als eigener Absatz."""
        widerruf = self.absatz("Widerrufsrecht (Art. 7 Abs. 3 DSGVO)")
        self.assertIn("mit Wirkung für die Zukunft", widerruf)
        self.assertIn("Derzeit beruht keine Verarbeitung dieser Seite auf einer Einwilligung.", widerruf)
        self.assertIn("Aufsichtsbehörde", self.absatz("Beschwerderecht (Art. 77 DSGVO)"))

    def test_github_nach_quellenpruefung(self):
        """Quellenprüfung 01.12.2026: GitHub nennt GitHub, Inc. oder GitHub B.V. als Verantwortlichen, ohne Zuordnung nach Region; die DPF-Zertifizierung
        nur als Angabe von GitHub, ohne bestimmte Gesellschaft (Listeneintrag nicht selbst gesehen)."""
        text = self.text()
        self.assertIn("Anbieter ist GitHub. Verantwortlicher ist laut GitHub die GitHub, Inc., 88 Colin P. Kelly Jr. St., San Francisco, CA 94107, USA, "
                      "oder die GitHub B.V., Prins Bernhardplein 200, 1097 JB Amsterdam, Niederlande.", text)
        self.assertNotIn("für Nutzer in der EU", text)
        self.assertIn("GitHub ist nach eigenen Angaben unter dem EU-US Data Privacy Framework zertifiziert.", text)
        self.assertNotIn("GitHub ist nach dem EU-US Data Privacy Framework zertifiziert", text)
        self.assertIn("aus Sicherheitsgründen protokolliert", text)

    def test_wortlaut_nach_dem_endtext(self):
        """Prüfung 01.12.2026: Sicherungsdatei bleibt auf dem Gerät, Apple mit Verantwortlicher und Standardvertragsklauseln (Art. 13 Abs. 1 lit. f),
        Rechtsgrundlage zum Browser-Speicher mit Einschränkung „unbedingt erforderlich“, ohne ungeprüften DSK-Verweis, Hinweis auf die DSGVO-Grundlagen."""
        text = self.text()
        self.assertNotIn("oder eine Sicherungsdatei erstellst", text)
        self.assertIn("Deine App-Inhalte werden nur dann an GitHub übertragen, wenn du das Synchronisieren selbst einschaltest. Eine Sicherungsdatei "
                      "wird lokal auf deinem Gerät erstellt; wohin du sie danach speicherst oder überträgst, entscheidest du selbst.", text)
        email = self.absatz("E-Mail")
        for teil in ("Apple Distribution International Limited in Irland", "von Apple Inc. in den USA gespeichert", "durch Standardvertragsklauseln",
                     "Ich entferne deine E-Mail aus meinem Postfach", "Speicher- und Löschregeln von Apple"):
            self.assertIn(teil, email, teil)
        self.assertNotIn("Ich lösche deine E-Mail", email)
        grundlage = self.absatz("Rechtsgrundlage")
        self.assertIn("Die Ausnahme gilt nur, soweit die jeweiligen Speicherzugriffe tatsächlich unbedingt erforderlich sind.", grundlage)
        self.assertNotIn("Datenschutzkonferenz", grundlage)
        self.assertIn("Die Rechtsgrundlagen nach der DSGVO nenne ich in den einzelnen Abschnitten.", text)
        # Endtext mit den Code-Fakten (01.12.2026), wörtlich; Abweichung nur nach den Namensregeln („das Synchronisieren“, „beim Synchronisieren“,
        # „aus dem Synchronisieren“, Dateiname abgleich-….zsich).
        self.assertNotIn("Meine Entscheidung, die Seite über GitHub Pages bereitzustellen", text)
        self.assertIn("Die App selbst setzt keine Cookies. Sie legt diese Daten nur in deinem Browser ab; keine davon dient dem Wiedererkennen, der "
                      "Analyse oder der Werbung. Beim normalen Betrieb der App werden sie nicht an GitHub oder an mich übertragen. Eine Ausnahme ist das "
                      "von dir eingeschaltete Synchronisieren: Dabei werden die unter 4. beschriebenen verschlüsselten Sync-Dateien und die nötigen "
                      "technischen Angaben an GitHub übermittelt.", text)
        self.assertIn("Dazu Merker der App, unter anderem die zuletzt gezeigten Seiten (damit sie sofort wieder erscheinen, sie können deine Zeiten "
                      "enthalten), eine laufende Pause und ein Fehlerprotokoll (Zeitpunkt, Seite und Text des Fehlers, ohne deine Zeiten und Einträge).", text)
        self.assertNotIn("Fehlerprotokoll ohne Zeiten und Datumsangaben", text)   # fehlerMerken speichert den Zeitpunkt (grundlage.js)
        self.assertIn("deine Einträge, die Einstellungen der App, Sicherungen, die die App selbst anlegt, und die Gerätedatei mit einer zufälligen "
                      "Kennung dieses Geräts. Wenn du das Synchronisieren eingerichtet hast, stehen in der Gerätedatei auch Token und Schlüssel (siehe 4.).",
                      self.absatz("Datenbank im Browser (IndexedDB)"))
        self.assertIn("die IP-Adressen der Besucher werden aus Sicherheitsgründen protokolliert).", text)
        self.assertIn("Die Sync-Dateien und ihre Commits bleiben in deinem Repo, bis du sie dort löschst – auch wenn du die App auf deinem Gerät "
                      "zurücksetzt. Nimmst du ein Gerät in der App aus dem Synchronisieren, löscht die App dessen Sync-Datei; in der Commit-Geschichte "
                      "des Repos bleibt sie, bis du die Geschichte dort löschst.", text)
        self.assertIn("(die App legt dabei vorher eine Sicherung des alten Stands im Browser an)", text)

    def test_loeschweg_nennt_die_sicherung_beim_zuruecksetzen(self):
        """Gegen den Code geprüft (routen_sicherung._werkseinstellungen): Zurücksetzen sichert den Stand davor im Datenordner; vollständig nur über die
        Website-Daten des Browsers."""
        text = self.text()
        self.assertIn("Sicherung des alten Stands", text)
        self.assertIn("Website-Daten dieser Seite", text)

    def test_stil_nur_mit_passendem_hash(self):
        """Debugging 29.11.2026: Die Richtlinie erlaubt genau den eigenen <style>-Block per sha256 statt 'unsafe-inline'. Der Browser rechnet nach dem
        Einlesen mit LF-Zeilenenden; ändert sich der Block, muss der Hash mit, sonst bliebe die Seite ungestaltet."""
        import base64
        import hashlib
        stil = re.search(r"<style>(.*?)</style>", self.html, re.S)[1].replace("\r\n", "\n")
        erwartet = "'sha256-" + base64.b64encode(hashlib.sha256(stil.encode("utf-8")).digest()).decode() + "'"
        csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', self.html)[1]
        self.assertIn(f"style-src {erwartet};", csp)
        self.assertNotIn("unsafe", csp)
        self.assertNotIn("style=", self.html)                                         # Hash gilt nicht für style-Attribute

    def test_hell_und_dunkel_nach_system(self):
        self.assertIn("@media (prefers-color-scheme: dark)", self.html)
        self.assertIn('<meta name="color-scheme" content="light dark">', self.html)

    def test_readme_des_app_repos_verlinkt_die_seite(self):
        readme = lesen("APP-REPO.md", self.ANBINDUNG)
        self.assertIn("({{PAGES-ADRESSE}}datenschutz.html)", readme)

    def test_fusszeile_datenschutz_ueberall(self):
        """Link „Datenschutz“ in jeder Fassung (Entscheidung des Entwicklers 24.11.2026): ab Werk zum Hilfe-Eintrag, nur auf GitHub Pages
        zur Seite datenschutz.html; dieselbe Web-App vom eigenen Server (…/mobil/) hat die Seite nicht."""
        js = alle_skripte()
        self.assertIn('return PLATTFORM === "browser" && location.hostname.endsWith(".github.io");', block(js, "function aufPages("))
        link = block(js, "function datenschutzLink(")
        self.assertIn('if (aufPages() && a) { a.href = DATENSCHUTZ_SEITE; a.removeAttribute("data-modul"); }', link)
        self.assertIn('const DATENSCHUTZ_SEITE = "datenschutz.html";', js)
        self.assertIn("datenschutzLink();", lesen("anlauf.js"))
        self.assertIn('<a id="datenschutz-link" href="#/hilfe/datenschutz" data-modul="hilfe">Datenschutz</a>', lesen("index.html"))

class WeitergabeMitWebApp(unittest.TestCase):
    """Die Web-App kommt als Ordner „docs“ in die Weitergabe (GitHub Pages), aber nur ein Bau der aktuellen Version."""

    def setUp(self):
        """Lädt weitergabe_bauen; überspringt den Test außerhalb des Quellprojekts."""
        try:
            from werkzeuge.bauen import weitergabe_bauen                               # fehlt in der Weitergabe-Kopie selbst
        except ImportError:
            self.skipTest("nur im Quellprojekt")
        self.wb = weitergabe_bauen

    def test_anmeldedienst_geht_leer_mit(self):
        """Auftrag 18.11.2026: Die NAS-Variante mit Anmeldedienst gehört in die öffentliche Kopie, immer leer (ohne Personen, ohne Personenliste);
        die erste angelegte Person wird Admin. Seine Tests gehen mit."""
        self.assertNotIn("test_anmeldedienst.py", self.wb.OHNE_TESTS)
        quelle = lesen("werkzeuge/bauen/weitergabe_bauen.py", os.path.join(HIER, ".."))
        self.assertIn('os.path.join(QUELLE, "anmeldedienst")', quelle)
        self.assertIn('"anmeldedienst.json"', quelle)

    def test_bau_hat_nur_lf_zeilenenden(self):
        """Code-Review F1: Git und GitHub Pages liefern LF. Summen über CRLF aus dem Arbeitsordner passten dort nie."""
        lager = os.path.join(HIER, "..", "build", "pyodide-" + web_bauen.PYODIDE)
        if not web_bauen.lager_vollstaendig(lager):
            self.skipTest("Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
        seite = web_bauen.dateien_sammeln(lager)
        self.assertEqual([n for n, i in seite.items() if n.endswith(web_bauen.TEXT_ENDUNGEN) and not n.startswith("pyodide/") and b"\r\n" in i], [])

    def test_kopie_mit_docs_bricht_ohne_lager_ab(self):
        """Code-Review S4: Ohne Lager darf der Bau die veröffentlichte Web-App nicht still aus der Kopie löschen."""
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, "docs"))
            open(os.path.join(ordner, "docs", "merk"), "w").close()
            alt = web_bauen.PYODIDE
            web_bauen.PYODIDE = "gibt-es-nicht"
            try:
                with self.assertRaises(SystemExit):
                    self.wb.bauen(ordner)
            finally:
                web_bauen.PYODIDE = alt
            self.assertTrue(os.path.isfile(os.path.join(ordner, "docs", "merk")))

    def test_web_bauen_loescht_keinen_fremden_ordner(self):
        with tempfile.TemporaryDirectory() as ordner:
            open(os.path.join(ordner, "wichtig.txt"), "w").close()
            lager = os.path.join(HIER, "..", "build", "pyodide-" + web_bauen.PYODIDE)
            if not web_bauen.lager_vollstaendig(lager):
                self.skipTest("Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
            with self.assertRaises(SystemExit):
                web_bauen.bauen(ordner)
            self.assertTrue(os.path.isfile(os.path.join(ordner, "wichtig.txt")))

    def test_app_repo_enthaelt_nur_web_app_und_anleitung(self):
        """Das öffentliche Repo für GitHub Pages: gebaute Web-App und Anleitung, kein Quelltext-Ordner, keine privaten Angaben."""
        lager = os.path.join(HIER, "..", "build", "pyodide-" + web_bauen.PYODIDE)
        if not web_bauen.lager_vollstaendig(lager):
            self.skipTest("Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, ".git"))
            self.wb.app_repo_bauen(ordner)
            self.wb.app_repo_bauen(ordner)                         # ein zweiter Bau ersetzt den ersten
            self.assertEqual(sorted(os.listdir(ordner)), [".git", ".gitattributes", "LICENSE", "README.md", "docs"])
            self.assertTrue(os.path.isfile(os.path.join(ordner, "docs", "index.html")))
            self.assertEqual(self.wb.pruefen(ordner), [])
            with zipfile.ZipFile(os.path.join(ordner, "docs", "pyodide", "python_stdlib.zip")) as bibliothek:   # bauen() kompiliert vor (web_bauen.vorkompilieren)
                self.assertEqual([n for n in bibliothek.namelist() if n.endswith(".py")], [])

    def test_app_repo_zweiter_bau_ersetzt_den_ersten(self):
        """Ein zweiter Bau ersetzt den ersten; im App-Repo liegen nur .git, .gitattributes, LICENSE, README.md und docs."""
        from unittest import mock
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, ".git"))
            with mock.patch.object(self.wb, "web_app_bauen", return_value=True):
                self.wb.app_repo_bauen(ordner)
                self.wb.app_repo_bauen(ordner)                     # ein zweiter Bau ersetzt den ersten (LICENSE ist kein fremder Teil)
            self.assertEqual(sorted(os.listdir(ordner)), [".git", ".gitattributes", "LICENSE", "README.md", "docs"])   # docs: nur die Datenschutz-Seite, die Web-App ist hier nachgestellt
            with open(os.path.join(ordner, "LICENSE"), "rb") as kopie, open(os.path.join(HIER, "..", "LICENSE"), "rb") as quelle:
                self.assertEqual(quelle.read(), kopie.read())     # eigene Lizenz (PolyForm Noncommercial seit 05.12.2026)

    def test_app_repo_mit_datenschutz_seite(self):
        """Auftrag 23.11.2026: Die Datenschutzerklärung (mobil/web/datenschutz.html) liegt im App-Repo unter docs/, mit LF.
        Nicht im Dienst-Skript: Schutzprogramme schreiben in HTML-Seiten, eine geänderte Seite verhinderte sonst das Einrichten der App."""
        from unittest import mock
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, ".git"))
            with mock.patch.object(self.wb, "web_app_bauen", return_value=True):
                self.wb.app_repo_bauen(ordner)
            with open(os.path.join(ordner, "docs", "datenschutz.html"), "rb") as f:
                seite = f.read()
            self.assertNotIn(b"\r\n", seite)
            self.assertEqual(seite, lesen("datenschutz.html", os.path.join(HIER, "..", "mobil", "web")).encode("utf-8").replace(b"\r\n", b"\n"))
            self.assertIn("datenschutz.html)", open(os.path.join(ordner, "README.md"), encoding="utf-8").read())
        self.assertNotIn("datenschutz", lesen("sw.js", os.path.join(HIER, "..", "mobil", "web")))

    def test_app_repo_baut_nicht_in_fremden_ordner(self):
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, "app"))
            with self.assertRaises(SystemExit):
                self.wb.app_repo_bauen(ordner)
            self.assertTrue(os.path.isdir(os.path.join(ordner, "app")))

    def test_ohne_lager_wird_nichts_gebaut(self):
        with tempfile.TemporaryDirectory() as ordner:
            self.assertFalse(self.wb.web_app_bauen(ordner, os.path.join(ordner, "kein-lager")))     # nie aus dem Netz laden
            self.assertFalse(os.path.exists(os.path.join(ordner, "docs")))

    def test_frischer_bau_kommt_nach_docs(self):
        lager = os.path.join(HIER, "..", "build", "pyodide-" + web_bauen.PYODIDE)
        if not os.path.isfile(os.path.join(lager, "pyodide.mjs")):
            self.skipTest("Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
        with tempfile.TemporaryDirectory() as ordner:
            self.assertTrue(self.wb.web_app_bauen(ordner))
            self.assertIn(f"?v={server.VERSION}", lesen("index.html", os.path.join(ordner, "docs")))
            self.assertTrue(os.path.isfile(os.path.join(ordner, "docs", ".nojekyll")))
            self.assertEqual(self.wb.pruefen(ordner), [])

    def test_fremde_archive_gehoeren_nicht_in_die_kopie(self):
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, "app"))
            for name in ("sicherung.zip", "alt.zsich", "paket.tar.gz", "rad.whl", "kopie.sqlite"):
                open(os.path.join(ordner, "app", name), "wb").close()
            self.assertEqual(len(self.wb.pruefen(ordner)), 5)

    def test_private_adressen_und_schluessel_sind_ein_fund(self):
        """Sicherheitscheck 16.11.2026: weitere private Adressbereiche, Rechnernamen, Schlüsseldateien."""
        with tempfile.TemporaryDirectory() as ordner:
            for nr, text in enumerate(("Adresse 10." + "1.2.3", "Adresse 172." + "20.1.1", "fritz" + ".box", "DESKTOP-" + "ABC1234", "-----BEGIN RSA PRIVATE " + "KEY-----", "C:" + chr(92) + "Vaults")):
                with open(os.path.join(ordner, f"n{nr}.md"), "w", encoding="utf-8") as f:
                    f.write(text + "\n")
            for name in ("keystore.properties", ".env", "x.pem"):
                open(os.path.join(ordner, name), "w").close()
            self.assertEqual(len(self.wb.pruefen(ordner)), 9)
            self.assertEqual(self.wb.VERBOTEN.search("Version 10.0 und 172.5.1.1 und 3.10.2.1"), None)     # keine falschen Treffer

    def test_rechnerpfade_sind_ein_fund(self):
        with tempfile.TemporaryDirectory() as ordner:
            with open(os.path.join(ordner, "notiz.md"), "w", encoding="utf-8") as f:
                f.write("liegt unter C:" + chr(92) + "Users" + chr(92) + "jemand\n")
            self.assertEqual(len(self.wb.pruefen(ordner)), 1)


class WebAppSchutz(unittest.TestCase):
    """Schutz der eigenständigen Web-App. Eigene Klasse, damit die Tests auch in der Weitergabe-Kopie laufen."""

    def test_dienst_skript_prueft_die_summe_vor_dem_einlagern(self):
        sw = lesen("sw.js", os.path.join(HIER, "..", "mobil", "web"))
        self.assertLess(sw.index("summe.startsWith(DATEIEN[datei])"), sw.index("await neu.put(name, antwort)"))
        self.assertIn('if (datei === "index.html") return (await antwort.clone().text()).includes("start.js?v=" + VERSION);', sw)
        self.assertIn('let antwort = IMMER_FRISCH.includes(datei) ? null : await caches.match(name);', sw)
        self.assertIn('const IMMER_FRISCH = ["index.html", "kern.js"];', sw)   # kern.js mit dem Kopf seiner Antwort (server.WORKER_CSP), nicht der Kopie ohne ihn   # Startseite nie aus einem alten Lager               # die Startseite verändern Schutzprogramme (Virenschutz), sie ist ausgenommen

    def test_web_app_laeuft_nicht_eingebettet(self):
        self.assertIn("window.top !== window.self", lesen("start.js", os.path.join(HIER, "..", "mobil", "web")))

    def test_seitenaufruf_auf_die_api_nur_lesend(self):
        # Prüfung 18.11.2026: Ein Formular einer fremden Seite kommt als Seitenaufruf ohne Fenster an und erschiene Python als „same-origin“
        sw = lesen("sw.js", os.path.join(HIER, "..", "mobil", "web"))
        self.assertIn('if (anfrage.mode === "navigate" && anfrage.method !== "GET") return jsonAntwort(405, "Nicht erlaubt");', sw)
        self.assertLess(sw.index('anfrage.mode === "navigate"'), sw.index("const fenster ="))

    def test_api_antworten_laufen_nie_als_seite(self):
        # das Dienst-Skript lässt nur wenige Kopfzeilen durch; eine per Seitenaufruf geöffnete Antwort bekäme sonst keine Richtlinie
        self.assertIn("kopf.set(\"Content-Security-Policy\", \"default-src 'none'; sandbox\");", lesen("sw.js", os.path.join(HIER, "..", "mobil", "web")))

    def test_erster_start_rechnet_erst_mit_geprueften_dateien(self):
        # ohne Dienst-Skript käme der Rechenkern beim ersten Start ungeprüft (und doppelt) aus dem Netz
        start = lesen("start.js", os.path.join(HIER, "..", "mobil", "web"))
        self.assertIn("const erst = !eigenerDienst();", start)
        self.assertLess(start.index("if (erst) await dienstAnmelden();"), start.index("const bereit = kernStarten(person);"))

    def test_oberflaeche_laedt_gleichzeitig_mit_dem_rechenkern(self):
        # seit 22.11.2026 auch beim Folgestart: Mit Bytecode ist der Rechenkern schnell, nacheinander kostete die Oberfläche gemessen rund 1,4 s (4× gedrosselt)
        start = lesen("start.js", os.path.join(HIER, "..", "mobil", "web"))
        self.assertIn("const frueh = selbsttest ? null : oberflaecheLaden();", start)
        self.assertLess(start.index("const frueh ="), start.index("const kernMs = await bereit;"))

    def test_rechenkern_spricht_nur_mit_erlaubten_zielen(self):
        # die Richtlinie der Seite gilt nicht für den Arbeitsfaden; Python geht dort per XHR ins Netz (GitHub-Sync)
        kern = lesen("kern.js", os.path.join(HIER, "..", "mobil", "web"))
        self.assertIn('const ERLAUBT = [self.location.origin, "https://api.github.com"];', kern)
        self.assertLess(kern.index("XMLHttpRequest.prototype.open = function"), kern.index("await loadPyodide("))
        self.assertIn("self.fetch = (ziel, ...rest) =>", kern)

    def test_gescheitertes_update_wird_gemeldet(self):
        self.assertIn("Das Update der App ließ sich nicht laden", lesen("start.js", os.path.join(HIER, "..", "mobil", "web")))

    def test_csp_der_web_app_endet_mit_strichpunkt(self):
        self.assertTrue(web_bauen.CSP.rstrip().endswith(";"))     # Schutzprogramme hängen eigene Angaben an; ohne Strichpunkt entsteht eine kaputte Richtlinie


class EigenerServerAlsSpeicherort(unittest.TestCase):
    """Seit 20261116.2400: Die Web-App unter …/mobil/ teilt sich die Adresse mit der Server-Oberfläche und braucht eigenen Speicher; sie synchronisiert selbst mit der Ablage."""

    def test_eigene_namen_fuer_speicher_und_cookies(self):
        js, start = lesen("app.js"), lesen("start.js", os.path.join(HIER, "..", "mobil", "web"))
        self.assertIn('EIGEN = ORT === "/" ? "" : ORT;', js)
        self.assertEqual(re.findall(r'localStorage\.(?:getItem|setItem)\((?!EIGEN \+)', js), [])          # kein Schlüssel ohne den Ort davor
        self.assertEqual(re.findall(r"document\.cookie = .*", js), ['document.cookie = name + "=" + wert + "; path=" + ORT + "; SameSite=Lax; max-age=" + (wert ? KEKS_DAUER_S : 0) + COOKIE_SICHER;'])   # nur einstellungKeks, nie in der Web-App
        self.assertIn("const vorsilbe = EIGEN + KEKS_SPEICHER;", start)                                    # der Rechenkern sieht nur die eigenen Einstellungen

    def test_doku_verspricht_keine_cookies_der_web_app(self):
        """mobil/web/README.md und die Anleitung für andere (WEITERGABE.md; in der Quelltext-Kopie heißt sie README.md) sagen: keine Cookies."""
        wurzel = os.path.join(HIER, "..")
        with open(os.path.join(wurzel, "mobil", "web", "README.md"), encoding="utf-8") as f:
            mobil = f.read()
        anleitung = os.path.join(wurzel, "WEITERGABE.md")
        with open(anleitung if os.path.isfile(anleitung) else os.path.join(wurzel, "README.md"), encoding="utf-8") as f:
            weitergabe = f.read()
        self.assertNotIn("`m_` vor jedes Cookie", mobil)
        self.assertIn("Cookies setzt die Web-App nicht", mobil)
        self.assertNotIn("eigene Namen für Speicher und Cookies", weitergabe)
        self.assertIn("setzt keine Cookies", weitergabe)

    def test_web_app_gleicht_selbst_mit_dem_server_ab(self):
        js = lesen("app.js")
        self.assertIn('const ABLAGE = "../api/ablage";', js)
        self.assertIn('if (PLATTFORM !== "browser" || !EIGEN || !syncErlaubt() || ohneNetz()) return null;', js)               # nur vom eigenen Server geladen, nie von GitHub Pages aus
        self.assertIn("netzAutomatik().finally(githubAutomatik);", js)   # GitHub erst, wenn NETZ bekannt ist
        sw = lesen("sw.js", os.path.join(HIER, "..", "mobil", "web"))
        self.assertIn("!url.pathname.startsWith(BASIS)) return;", sw)
        self.assertIn("/^zeiterfassung-\\d/.test(name) && name !== LAGER", sw)                               # Review 4: das Lager der Server-Oberfläche bleibt stehen
        import re                                                                                            # jeder Knopf und jedes Feld der Oberfläche muss angemeldet sein, sonst tut es still nichts
        self.assertEqual(set(re.findall(r'kl\("(\w+)"', js)) - {"name"} - set(re.findall(r"\w+", re.search(r"const AKTIONEN = \{([^}]*)\}", js).group(1))), set())
        self.assertEqual(set(re.findall(r'data-wechsel="(\w+)"', js)) - set(re.findall(r"\w+", re.search(r"const WECHSEL = \{([^}]*)\}", js).group(1))), set())
        self.assertIn("if (KEINE_ABLAGE) return;", js)                                                       # Review 8: ohne Ablage kein Zeitgeber                                       # Anfragen außerhalb der App gehen ins Netz


class Bedienung18November(unittest.TestCase):
    """Optimierungs-Schleife 18.11.2026: Startseite schneller, Doppeltipp, Eingaben bleiben, Rückmeldungen."""

    def test_barrierefreiheit_fokus_sichtbar_und_seitenwechsel(self):
        """A11y-Review Runde 7: Fokus nicht unter Kopf-/Tableiste (2.4.11), Seitenwechsel über die Navigation setzt den Fokus auf die Überschrift."""
        css = lesen("style.css")
        html = lesen("index.html")
        self.assertIn("scroll-padding-bottom:calc(96px + var(--sicher-unten))", css)
        self.assertIn('<h1 id="titel" tabindex="-1">', html)
        self.assertIn('seite !== zeigen.letzteSeite && !document.activeElement?.closest("[role=tablist]")) $("#titel").focus({preventScroll: true});', self.js)

    def test_barrierefreiheit_jahr_toast_kalender(self):
        """A11y-Review Runde 5: Grenze nicht nur über Rot, Balken mit Wert, Tabelle benannt, lange Meldungen länger, Kalender sagt heute/frei."""
        self.assertIn('<span class="sr"> über der Grenze</span>', self.js)
        self.assertIn('${m.name}: Quote ${q === null ? "keine" : m.text.quote}', self.js)
        self.assertIn('{klasse: "jahr-tab", label: `Monate ${jahr}`', self.js)
        self.assertIn("String(text).length * TOAST_MS_JE_ZEICHEN", self.js)
        self.assertIn('${istHeute ? ", heute" : ""}${z.frei ? ", frei" : ""}', self.js)          # Raster (Runde 2.4)
        self.assertIn(".sr{position:absolute", lesen("style.css"))

    def test_barrierefreiheit_gruppen_auswahl_fehler(self):
        """A11y-Review 18.11.2026: Gruppen-Label überschrieb den Namen des ersten Radios/Kästchens; gewählt nur über die Klasse; Fehler nicht am Feld."""
        self.assertIn('n.setAttribute("role", n.querySelector("input[type=radio]") ? "radiogroup" : "group")', self.js)
        self.assertIn("!felder[0].closest(\"label\")", self.js)                    # Feld in eigenem <label> behält seinen Namen
        self.assertRegex(self.js, r'const GEWAEHLT = "[^"]*, \.auto-knopf";')                    # auch „Automatisch“ meldet gewählt
        self.assertIn('attributeFilter: ["class"]', self.js)                          # aria-pressed folgt dem Umschalten
        self.assertIn('ziel.setAttribute("aria-describedby", box.id);', self.js)
        self.assertIn('f.setAttribute("aria-invalid", "true");', self.js)
        self.assertIn('id="pf-farbe" aria-label=', self.js)
        self.assertIn('Quote ${v.quote}${v.rot ? ", über der Grenze" : ""}', self.js)
        self.assertIn('class="lade" role="status"', self.js)
        self.assertIn('role="dialog" aria-label="Erklärung: ${thema}"', self.js)   # Screenreader-Durchgang 05.12.2026: mit Thema

    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def test_startseite_holt_alles_gleichzeitig(self):
        self.assertIn('start: async () => (await Promise.all([browserWahlHtml(true), seiteStart()])).join(""),', self.js)

    def test_beim_start_nur_eine_abfrage_des_syncs(self):
        start = self.js[self.js.index('fetch("api/version")'):]
        start = start[:start.index("\n", start.index("\n}).catch(") + 1)]     # die ganze Anweisung bis zu ihrem catch in Spalte 0, nicht, was in der Ladereihenfolge dahinter steht
        start += block(self.js, "async function voreinstellungUebernehmen()")   # läuft beim Start mit
        self.assertNotIn('api("GET", "/abgleich")', start)
        self.assertNotIn("syncSymbolLaden()", start)
        self.assertNotIn("seiteAktuellHalten()", start)

    def test_knopf_ist_waehrend_der_anfrage_gesperrt(self):
        self.assertIn('if (e.tagName === "BUTTON" && !OHNE_SPERRE.includes(e.dataset.klick)) sperren(e, r);', self.js)
        for knopf in ("s-start", "s-stop", "s-weg", "e-ok", "e-leer"):
            self.assertIn(f'$("#{knopf}").onclick = gesperrt(', self.js)
        self.assertIn('$("#e-ok").onclick = gesperrt(() => senden(formWerte()));', self.js)   # die Sperre braucht das Ergebnis der Anfrage

    def test_sperre_nimmt_dem_knopf_nicht_den_fokus(self):
        # disabled auf dem fokussierten Knopf schickt den Fokus an den Seitenanfang (Tastatur, Screenreader); gefunden mit pruef_design
        sperre = block(self.js, "function sperren(")
        self.assertNotIn("disabled = true", sperre)
        self.assertIn('knopf.setAttribute("aria-disabled", "true")', sperre)
        self.assertIn('if (!e || e.disabled || beschaeftigt(e)) return;', self.js)

    def test_sync_fehler_laesst_die_eingaben_stehen(self):
        fang = block(self.js, "async function syncSenden(")
        self.assertNotIn("catch (e) { await syncKarte();", fang)

    def test_rueckmeldungen_fuer_screenreader(self):
        self.assertIn('t.setAttribute("role", "status")', self.js)
        self.assertNotIn("alert(e.message)", self.js)                       # Fehler stehen an der Karte, nicht im Browser-Dialog

    def test_eigene_rueckfragen_statt_browser_dialog(self):
        # Browser-Dialoge ignorieren Hell/Dunkel und Akzent und zeigen in den Apps eine Herkunftszeile
        import re
        self.assertEqual(re.findall(r"(?<![\w.])(?:confirm|alert)\(", self.js), [])
        frage = block(self.js, "function frage(")
        self.assertIn('$("#frage-nein").focus(', frage)                        # Enter aus Versehen löscht nichts
        self.assertIn('class="${gefahr ? "gef" : "prim"}"', frage)
        self.assertIn("function rueckfrageBeenden() { const r = blattZuRueck; blattZuRueck = null; return !!r && r(); }", self.js)   # Esc und Tipp daneben heißen nein
        self.assertIn("if (rueckfrageBeenden()) return;", block(self.js, "function blattZu("))
        self.assertIn("inh.replaceChildren(...vorher.knoten)", frage)          # Abbrechen im offenen Blatt (Stempeluhr, Abschnitt): Eingaben bleiben stehen (Review 18.11.2026)
        self.assertIn("catch (e) { toastFehler(e.message); } } };", self.js)          # Fehler beim Löschen eines Abschnitts sichtbar
        self.assertIn("darstellung();\ntoastFeld();", self.js)                 # Live-Region von Anfang an da

    def test_geerbte_namen_sind_keine_seiten(self):
        self.assertIn("Object.hasOwn(SEITEN, hashTeile()[0])", self.js)


class UeberallHhMm(unittest.TestCase):
    """Meldung 16.11.2026: Zeiten überall als hh:mm (vorher mal „8:12“, mal „08:12“). Dazu der Kalender-Knopf am iPhone."""

    def test_saldo_und_sync_zweistellig(self):
        from daten import sync
        from kern import woche
        self.assertEqual([woche.fmt_saldo(m) for m in (378, -102, 0, -2400, 6000)], ["+06:18", "−01:42", "+00:00", "−40:00", "+100:00"])
        self.assertEqual(sync._hhmm(465), "07:45")

    def test_sync_nutzt_gemeinsames_hhmm(self):
        """Fund F16: sync formatiert hh:mm nicht selbst, sondern über kern.zeit.fmt_hhmm; Ausgabe wie die alte Kopie, auch für 0 und negativ."""
        from daten import sync
        from kern import zeit
        self.assertIs(sync._hhmm, zeit.fmt_hhmm)
        for m, text in ((0, "00:00"), (1, "00:01"), (465, "07:45"), (6000, "100:00"), (-1, "-1:59"), (-30, "-1:30"), (-60, "-1:00")):
            self.assertEqual(sync._hhmm(m), text)

    def test_meldungen_nennen_zeiten_zweistellig(self):
        for name in ("daten/konfig.py", "kern/regeln.py"):
            for meldung in re.findall(r'raise \w+\("([^"]*)"', lesen(name, os.path.join(WEB, ".."))):
                self.assertIsNone(re.search(r"(?<![\d:])\d:\d\d(?!\d)", meldung), meldung)

    def test_oberflaeche_schreibt_stunden_zweistellig(self):
        js = lesen("app.js")
        self.assertIn('+ pad(Math.floor(a / 60)) + ":" + pad(a % 60)', js)             # hhmm(): Dauer, Saldo, Konto
        self.assertIn("`${pad(Math.floor(s / 3600))}:", js)                             # laufende Stempeluhr
        self.assertIn("`${pad(d.getHours())}:", js)                                     # vorbelegte Uhrzeit
        self.assertIn('pad(+h) + ":" + pad(+m)', js)                                  # Eingaben: 7:45 wird 07:45 (uhrAus in bausteine/dauer.js)
        self.assertIsNone(re.search(r"(?<!h)h:mm", js))                                 # Hinweise und Platzhalter nennen hh:mm
        for name in ("daten/konfig.py", "kern/zeit.py", "daten/stempel.py", *(n.replace(".", "/") + ".py" for n in apptext.namen())):
            self.assertIsNone(re.search(r"(?<!h)h:mm", lesen(name, os.path.join(WEB, ".."))), name)

    def test_kalender_knopf_am_handy_ist_das_datumsfeld_selbst(self):
        """iPhone: showPicker() und click() öffnen dort keinen Kalender. Am Tippgerät liegt deshalb das (unsichtbare) Datumsfeld über dem Knopf."""
        stil = lesen("style.css")
        self.assertIn("@media (pointer:coarse){.kal-wahl input{pointer-events:auto", stil)
        js = lesen("app.js")
        self.assertIn("kalenderOeffnen(feld)", block(js, "function zeitKalender("))     # Tag, Woche, Monat: ein Knopf über zeitKalender (Runde 2.3); der Export wählt aus einer Liste
        for kopf in ("async function seiteTag()", "async function seiteWoche()", "async function seiteMonat()"):
            self.assertNotIn("kalenderOeffnen(", block(js, kopf), kopf)
        self.assertNotIn("if (k.showPicker) k.showPicker(); else k.click();", js)


class SeiteNichtGeladen(unittest.TestCase):
    """Lässt sich eine Seite nicht laden (vertippte Adresse, Fehler des Dienstes), stand dort nur die Meldung. Jetzt führt ein Knopf zurück zur Übersicht."""

    def test_meldung_mit_weg_zurueck(self):
        zeigen = block(lesen("app.js"), "async function zeigen(")
        self.assertIn('meldung(seitenFehlerText(e)) + fehlerKnoepfe(e, name)', zeigen)   # Knöpfe: tests/test_fehlerzust_debug.py, bei 503 „Neu laden“ (test_starthaenger)


class StartFehlerBrichtUm(unittest.TestCase):
    """Die Fehlerseite der Web-App ohne Server hängt die Meldung des Browsers an; ihr langer Teil ohne Leerzeichen ragte bei 375 px 21 px über."""

    def test_meldung_bricht_ueberall_um(self):
        self.assertIn("#start.fehler p { color: #ff6961; overflow-wrap: anywhere; }", lesen("start.css", os.path.join(HIER, "..", "mobil", "web")))


class PunkteDesEntwicklersVom17(unittest.TestCase):
    """17.11.2026 morgens, Entscheidungen zu den offenen Hinweisen der Nacht."""

    def test_spielraum_nicht_gruen_wenn_die_quote_rot_ist(self):
        self.assertIn('<div class="spiel-kern ${ueber ? "ueber" : b.rot ? "knapp" : ""}">', lesen("app.js"))
        self.assertIn('${!ueber && b.rot ? "<small>Die Quote liegt gerade über der Grenze. Der Wert gilt für den ganzen Monat und stimmt nur, wenn die Zeit aus „Büro noch nötig“ noch dazukommt.</small>" : ""}', lesen("app.js"))
        self.assertIn('.spiel-kern.knapp{background:var(--gelbbg-fest)}.spiel-kern.knapp>b{color:var(--gelb-t)}', lesen("style.css"))   # Runde 2.8: Gelb statt Homeoffice-Orange (design.md F-F2); deckend seit 29.11.2026 (sichtfix)

    def test_leerer_tag_heisst_ueberall_gleich(self):
        js = lesen("app.js")
        self.assertNotIn('<span class="leer-tag">nichts eingetragen</span>', js)
        self.assertEqual(js.count("noch nichts eingetragen"), 1)                 # eine Tageszeile für Tag, Woche und Monat (seit 25.11.2026)

    def test_sync_karte_sagt_es_nur_einmal(self):
        js = lesen("app.js")
        self.assertEqual(js.count("Dieser Server ist der Speicherort"), 1)   # nur noch der Aufzählungspunkt
        self.assertIn("Handy und Windows-App legen ihre Einträge verschlüsselt hier ab.", js)

    def test_fern_oberflaeche_ohne_wiederherstellen_und_werkseinstellungen(self):
        js = lesen("app.js")
        self.assertIn('${(DEMO && DEMO.aktiv) || FERN ? "" : `<div class="card"><h2>Werkseinstellungen</h2>', js)
        self.assertIn('${FERN ? `<p class="hinweis">Wiederherstellen geht nur am Rechner, in der App dort.</p>` : `<p class="hinweis" id="wh-zsich" hidden>${WH_ZSICH_TEXT}</p>', js)


class MonatAmHandyNurPdf(unittest.TestCase):
    """17.11.2026: Im Handy-Design sind „Stempeluhr“, „Heute eintragen“ und „Export“ unter dem Monat doppelt (Plus in der Leiste, Menü). Dort bleiben nur das Monats-PDF
    und (seit U2, 10.12.2026) der Monatsnachweis."""

    def test_handy_zeigt_nur_das_pdf(self):
        """Seit D5 (Plan 09.12.2026) steht das Monats-PDF als Textknopf im Kopf der Karte der Zähler; in der Reihe bleibt am Handy nur der Nachweis."""
        self.assertIn('body[data-design=handy] .monat-schnell>:not(.nachweis){display:none}body[data-design=handy] .monat-schnell>.nachweis{flex:1}', lesen("style.css"))
        self.assertIn('<div class="knoepfe monat-schnell">', lesen("app.js"))
        self.assertIn('pdf = `api/monat/${jahr}/${monat}.pdf`', lesen("app.js"))
        self.assertIn('<a class="leise pdf keindruck" href="${pdf}">Monatsübersicht als PDF</a>', lesen("app.js"))


class HilfeFolgtDemDesign(unittest.TestCase):
    """17.11.2026: Die Hilfe nannte am Handy Knöpfe, die es dort nicht mehr gibt („Stempeluhr“ und „Export“ im Monat) und Wege aus der Seitenleiste des Web-Designs."""

    def test_wege_je_design(self):
        js = lesen("app.js")
        self.assertNotIn("ort = (gruppe, seite)", js)                           # Wege der Hilfe stehen über weg(seite, unterseite) (Runde 2.7)
        self.assertIn("Am Handy stempelst du mit der Stempel-Taste unten", js)
        self.assertNotIn("Plus-Taste", js)                                     # die Taste zeigt Start- und Stopp-Zeichen, kein Plus (22.11.2026)
        self.assertNotIn("auch über Monat → „Export“", js)                     # der Knopf im Monat ist seit 17.11.2026 in beiden Designs gestrichen
        for alt in ("<b>System → ", "<b>Berichte → ", "<b>Abwesenheit → ", "am Handy im Menü", "„Heute eintragen“ übernimmt das Tagessoll"):
            self.assertNotIn(alt, js)

    def test_urheberzeile_ohne_doppelpunkt(self):
        for name in ("app.js", "index.html", "sw.js"):
            self.assertNotIn("Co-Authored-By:", lesen(name))
            self.assertIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", lesen(name))
        import urheber
        self.assertNotIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", urheber.FUSS)      # seit 24.11.2026 nur Hilfe und Datenschutz (test_urheber)
        self.assertNotIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", urheber.VERMERK)


class MeldungenInKlartext(unittest.TestCase):
    """Fehlermeldungen nennen kein Feld der Schnittstelle („Art: …“, „aktion: …“), sondern sagen, was nicht stimmt."""

    def test_keine_feldnamen_als_meldung(self):
        import os
        for datei in ("server.py", "kern/planung.py"):
            py = apptext.alle() if datei == "server.py" else lesen(datei, os.path.join(WEB, ".."))
            self.assertNotIn('"Art: ', py)
            self.assertNotIn('"aktion: ', py)
            self.assertIn("Unbekannte Art. Möglich: ", py)
        self.assertIn("Unbekannte Aktion der Stempeluhr. Möglich: start, stop, beginn, verwerfen", apptext.alle())


class KalenderFuerScreenreader(unittest.TestCase):
    """Im Kalender steht die Art des Tages nur als farbiger Punkt. Jede Kachel sagt sie zusätzlich als Text (aria-label)."""

    def test_kachel_nennt_tag_und_art(self):
        js = lesen("app.js")
        was = block(js, "const rasterWas = z =>")                                                     # Raster (Runde 2.4): Name des Tag-Knopfs
        for teil in ('"Homeoffice " + z.ho', '"Büro " + z.dst', "ARTEN[z.art] || z.art", '"Feiertag " + z.feiertag', '"kein Eintrag"'):
            self.assertIn(teil, was)
        self.assertIn('const name = `${z.wt} ${z.tag}. ${MONATE[m.monat - 1]}${istHeute ? ", heute" : ""}${z.frei ? ", frei" : ""}: ${rasterWas(z)}`;', js)
        self.assertIn('aria-label="${esc(name)}"', js)

    def test_grafiken_sind_fuer_screenreader_ausgeblendet(self):
        """Ring der Quote und Plus-Zeichen sind Schmuck: Der Wert steht als Text daneben, der Knopf hat einen Namen."""
        import re
        js = lesen("app.js")
        self.assertIn('<svg viewBox="0 0 128 128" aria-hidden="true"><circle class="bahn"', js)
        self.assertIn('aria-label="Stempeluhr"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true">', js)

    def test_punkte_sind_nur_schmuck(self):
        self.assertIn('<small class="art-k" aria-hidden="true">', lesen("app.js"))              # Buchstabe: der Name des Tages sagt es schon


class JahrestabelleImWebDesignSchmal(unittest.TestCase):
    """Web-Design am Handy (Menüleiste links kostet 62 px): „100,00 %“ und „Summe“ waren in der Jahrestabelle abgeschnitten.
    Seit 25.11.2026 gibt es Web erst ab 900 px (Verschlankung); die Regeln für Web unter 900 px sind ausgebaut, hier bleiben die übrigen Prüfungen."""

    def test_mehr_platz_und_eigene_spalten(self):
        css = lesen("style.css")
        self.assertIn('{klasse: "jahr-tab", label: `Monate ${jahr}`, huelle: "jahr-tbl"', lesen("app.js"))

    def test_krank_phasen_nie_breiter_als_die_karte(self):
        css = lesen("style.css")
        self.assertIn("body[data-design=web] .phasen{grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr));gap:var(--a-3)}", css)
        self.assertNotIn("minmax(300px,1fr)", css)

    def test_pruefwerkzeug_merkt_eine_zu_breite_seite(self):
        """Am Handy vergrößert der Browser bei Überlauf das Fenster (innerWidth): Der Vergleich muss gegen die verlangte Breite laufen."""
        import os
        if not os.path.exists(os.path.join(WEB, "..", "..", "werkzeuge/pruefen/pruef_seiten.mjs")):   # fehlt in der Weitergabe-Kopie
            self.skipTest("nur im Quellprojekt")
        self.assertIn("Math.max(document.documentElement.scrollWidth, innerWidth) - ${breite}", lesen("werkzeuge/pruefen/pruef_seiten.mjs", os.path.join(WEB, "..", "..")))

    def test_schmalste_handys_320(self):
        """Bei 320 px ragten im Web-Design die Fußzeile und das Raster der Übersicht über den Rand. Die Fußzeile bricht nach ihrer eigenen Breite in Zeichen um (Container), damit auch große Schrift und Monospace (Terminal) passen."""
        css = lesen("style.css")
        self.assertIn(".fuss{container:fuss/inline-size}", css)
        self.assertIn("@container fuss (max-width:28ch){.fuss-zwei{white-space:normal}.fuss-strich{display:none}body .fuss .fuss-zwei a{display:block}}", css)
        self.assertNotIn("@media (max-width:369px){body[data-design=web] .fuss-zwei", css)
        self.assertIn("flex:0 0 max(var(--breite),min(100%,(var(--min) - var(--breite)) * 9999));min-width:0}", css)   # seit Plan 09.12.2026: nie breiter als die Spalte, zu schmal allein in der Reihe
        self.assertIn("@media (max-width:339px){body[data-design=handy] .jahr .heute-knopf{padding:0 7px!important}}", css)

    def test_alle_pruefwerkzeuge_messen_gegen_die_verlangte_breite(self):
        import os
        wurzel = os.path.join(WEB, "..", "..")
        if not os.path.exists(os.path.join(wurzel, "doku", "design_pruefung.js")):   # fehlt in der Weitergabe-Kopie
            self.skipTest("nur im Quellprojekt")
        self.assertIn("Math.max(document.documentElement.scrollWidth, innerWidth) - ${breite}", lesen("werkzeuge/pruefen/pruef_webapp.mjs", wurzel))
        js = lesen("design_pruefung.js", os.path.join(wurzel, "doku"))
        self.assertIn("const soll = Math.min(innerWidth, screen.width);", js)
        self.assertNotIn("scrollWidth - innerWidth", js)

    def test_marke_unter_400_einzeilig(self):
        """„Unter der 80-%-Grenze“ brach bei 375 px in zwei Zeilen um; mit 11 px passt die Marke in eine."""
        css = lesen("style.css")
        self.assertIn("@media (max-width:430px){.hero .txt .chip{font-size:var(--schrift-2)}}@media (max-width:399px){.hero .txt .chip{font-size:var(--schrift-1)}}", css)

    def test_vorschau_der_planung_buendig(self):
        """Die Vorschau-Zeilen der Urlaubsplanung standen am Handy 16 px weiter innen als alle anderen Zeilen (Rand der Vorschau plus Rand der Zeile)."""
        self.assertIn(".plan-vorschau{margin:10px 0 4px}body[data-design=handy] .plan-vorschau>.zeile,body[data-design=handy] #sich-info>.zeile{padding-left:0;padding-right:0}", lesen("style.css"))



class AbstandNachEingabe(unittest.TestCase):
    """Meldung vom 17.11.2026: Nach dem Festlegen des Passworts klebte der Aufklapper „Passwort neu festlegen“ am Passwortfeld,
    der Knopf „Jetzt synchronisieren“ am Kartenrand. Die Handy-Regeln nahmen an, davor stehe immer eine Zeile bzw. der Knopf sei das letzte Kind."""

    def test_aufklapper_am_handy_mit_abstand_nach_oben(self):
        self.assertIn("body[data-design=handy] .card>:is(details.jp-auf,details.auf){margin:12px 16px 16px}", lesen("style.css"))

    def test_knopfreihe_am_handy_mit_abstand_nach_unten_auch_vor_einer_meldung(self):
        css = lesen("style.css")
        self.assertIn("body[data-design=handy] .card>.knoepfe{margin-bottom:16px}", css)
        self.assertNotIn(".card>.knoepfe:last-child{margin-bottom", css)
        self.assertIn("body[data-design=handy] .card>[id$=meldung]:not(:empty){margin-bottom:14px}", css)

    def test_tippflaechen_aufklapper_im_blatt_und_erklaerfenster(self):
        css = lesen("style.css")
        self.assertIn(":is(details.jp-auf,details.auf) summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:var(--a-2);min-height:44px;", css)
        self.assertNotIn("details.vb", css, "alter Aufklapper vb hat keine Nutzer mehr (Einheitlichkeit P4)")
        self.assertIn("body[data-design] .hilfe-pop button{min-height:44px}", css)   # beide Designs seit 08.12.2026

    def test_monat_ohne_export_knopf_in_beiden_designs(self):
        """Meldung vom 17.11.2026: „Export“ im Monat entfällt überall, nicht nur am Handy. Der Weg bleibt „Export“ im Menü."""
        js = lesen("app.js")
        self.assertNotIn('href="#/export/${m.jahr}/${m.monat}">Export</a>', js)
        self.assertNotIn("auch über Monat → „Export“", js)

    def test_leiste_der_stempeluhr_fluchtet_mit_dem_inhalt(self):
        """Meldung vom 17.11.2026 (Vollbild): Die Leiste war links ausgerichtet und auf Textseiten breiter als die Karten."""
        css = lesen("style.css")
        self.assertIn("body[data-design=web] #stempel-banner{margin:6px auto 0;width:calc(100% - 64px);max-width:calc(var(--main-max) - 64px)}", css)   # bündig mit main (--main-max, ab 1600 px breiter)
        self.assertIn("[data-seite=steuer]) #stempel-banner{max-width:var(--lesebreite)}", css)

    def test_jahrestabelle_kopf_einzeilig(self):
        """Meldung vom 17.11.2026: Der Kopf der Jahrestabelle brach am Handy um („T“ über „DST“). Kürzere Namen, eine Zeile."""
        self.assertIn("""const kopf = ["Monat", ...(einOrt() ? ["Ist"] : ["Quote", "HO", "Büro", ["T <br>HO", ' class="t"'], ["T <br>Büro", ' class="t"']]), ["Url", ' class="u"'], "Soll"];""", lesen("app.js"))
        self.assertIn("table.jahr-tab th{font-size:round(up,clamp(11px,2.9vw,12px),1px);letter-spacing:0;white-space:nowrap;", lesen("style.css"))

    def test_bau_bricht_bei_design_befund_ab(self):
        wurzel = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("werkzeuge/bauen/web_bauen.py", "werkzeuge/bauen/weitergabe_bauen.py"):          # weitergabe_bauen.py fehlt in der Weitergabe-Kopie
            if os.path.isfile(os.path.join(wurzel, name)):
                self.assertIn("pruef_design.vor_dem_bau()", lesen(name, wurzel))

    def test_github_anleitung_im_wiki_readme_und_hilfe(self):
        """Wunsch vom 17.11.2026: ausführliche Anleitung für die Synchronisierung über GitHub. Seit 22.11.2026 (Auftrag „Alles über das Wiki“)
        steht sie nur noch im Wiki; die README des App-Repos verweist mit fester Adresse dorthin, die Hilfe behält ihre Kurzfassung."""
        wurzel = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertFalse(os.path.exists(os.path.join(wurzel, "mobil", "web", "GITHUB-ABGLEICH.md")))
        readme = lesen("APP-REPO.md", os.path.join(wurzel, "mobil", "web"))
        self.assertIn("(https://github.com/davidsaluda/zeiterfassung-app/wiki/GitHub-Synchronisieren)", readme)
        self.assertNotIn("ANLEITUNG-", readme)
        self.assertIn('  github: {titel: "Synchronisieren über GitHub"', lesen("app.js"))          # seit 23.11.2026 Kurzfassung, die Schritte im Wiki

    def test_module_und_schalter(self):
        """Wunsch vom 17.11.2026: Module abschaltbar (dann nirgends zu sehen), alle Ein/Aus-Schalter als Schieber, Export und Sicherung getrennt."""
        js, css = lesen("app.js"), lesen("style.css")
        self.assertIn('data-wechsel="modulSchalten"', js)
        self.assertIn('{modus: "ueberall", werte: {module_aus: aus}}', js)
        self.assertIn("document.body.dataset.ohne = (KONFIG.module_aus || []).join(\" \");", js)
        from daten import konfig
        for m in konfig.MODULE:
            if m in konfig.MODULE_OHNE_SCHALTER:                                                     # bleibt gültig (alte Sicherungen), ist aber immer an
                self.assertNotIn(f'"{m}"', js.split("const MODUL_GRUPPEN")[1].split("function moduleKarte")[0])
                continue
            self.assertIn(f'body[data-ohne~="{m}"] [data-modul="{m}"]', css)                       # jedes Modul hat seine Ausblend-Regel
            self.assertIn(f'"{m}"', js.split("const MODUL_GRUPPEN")[1].split("function moduleKarte")[0])   # und seinen Schalter
        self.assertNotIn("Aktiv · ausschalten", js)                                                 # Familientage: Schieber statt Text-Knopf
        self.assertIn('data-wechsel="familientageSchalten" aria-label="Familientage nutzen"', js)
        self.assertIn("export: seiteExport, sicherung: seiteSicherung, sync: seiteSync,", js)   # drei eigene Seiten
        self.assertIn('export: "Export & Auswertung", sicherung: "Sicherung", sync: "Synchronisieren",', js)
        for seite in ("monat", "woche", "horest", "jahr", "urlaub", "krank", "export", "sicherung", "hilfe"):   # jedes Menü ist ein Modul
            self.assertIn(f'{seite}: "{seite}"', js.split("const SEITE_MODUL = ")[1].split(";")[0])
        self.assertIn('sync: "abgleich"', js.split("const SEITE_MODUL = ")[1].split(";")[0])          # Seite „sync“, Modul-Schlüssel bleibt
        self.assertEqual(konfig.PROFILE_FEST[BUERO_HOMEOFFICE]["werte"]["module_aus"], [konfig.MONATSNACHWEIS])   # das Voreinstellungs-Profil schaltet alles außer dem Monatsnachweis wieder ein (16.12.2026)
        self.assertIn("!navWeg(hashTeile()[0])", js)   # abgeschaltete Seite führt zur Übersicht

    def test_homeoffice_modi_blenden_quote_und_ortswahl_aus(self):
        """Wunsch vom 17.11.2026: ohne Grenze keine Warnungen und kein HO-Spielraum; kein oder nur Homeoffice: ein Zeitfeld, keine Quote."""
        js = lesen("app.js")
        self.assertIn('const HO_MODI = {grenze: "mit Grenze", ohne: "ohne Grenze", kein: "kein Homeoffice", nur: "nur Homeoffice"};', js)
        self.assertIn("if (einOrt()) return festerOrt(id);", js)                                     # Stempeluhr: nichts zu wählen
        self.assertIn('${einOrt() ? festerOrt("e-ort") :', js)                                     # Tag bearbeiten: Kommen–Gehen ohne Ortswahl
        self.assertIn("if (einOrt()) return null;", js)                                           # Quote-Ampeln und Live-Zahlen nur mit zwei Orten (Auftrag 14.12.2026)
        self.assertIn('(n === "horest" && !mitGrenze()) || (n === "steuer" && hoModus() === "kein")', js)
        self.assertIn('...hoRegel($("#r-hm").value, zahlFeld("#r-ho"))', js)
        self.assertIn('if (modus === "grenze" && grenze <= 0) modus = "kein";', js)              # Meldung vom 17.11.2026: 0 % eintippen heißt kein Homeoffice
        self.assertIn("ho_grenze: Math.min(100, Math.max(1,", js)                                 # gespeichert bleibt 1–100 (ältere Fassungen beim Sync)
        self.assertIn("min-height:0;line-height:calc(var(--h) - 2px)", lesen("style.css"))                     # iOS: Datum mittig im Feld

    def test_design_pruefung_auch_bei_aenderung_der_python_dateien(self):
        """Seit 18.11.2026 (Entscheidung der Leitung, vorher Wunsch vom 17.11.2026 „nur Oberfläche“): app/*.py liefert Bildinhalte (Meldungen,
        Demo-Tage, Zahlen), eine Änderung dort löst vor dem Bau eine neue Design-Prüfung aus, ebenso eine in app/web."""
        wurzel = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if not os.path.isfile(os.path.join(wurzel, "pruef_design.py")):
            self.skipTest("pruef_design.py fehlt in der Weitergabe-Kopie")
        sys.path.insert(0, wurzel)
        import pruef_design
        with tempfile.TemporaryDirectory() as t, mock.patch.object(pruef_design, "HIER", t):
            os.makedirs(os.path.join(t, "app", "web"))
            def schreiben(name, text):
                """Schreibt eine Datei in den app-Ordner der Test-Kopie."""
                with open(os.path.join(t, "app", name), "w", encoding="utf-8") as f:
                    f.write(text)
            schreiben("server.py", "a"); schreiben(os.path.join("web", "app.js"), "a")
            vorher = pruef_design._stand()
            schreiben("server.py", "b")
            self.assertNotEqual(vorher, pruef_design._stand())
            vorher = pruef_design._stand()
            schreiben(os.path.join("web", "app.js"), "b")
            self.assertNotEqual(vorher, pruef_design._stand())


if __name__ == "__main__":
    unittest.main()


class ReviewAchtzehnterNovember(unittest.TestCase):
    """Review 18.11.2026: Zurückkehren in die App still und ohne doppeltes Neuzeichnen, auch beim Öffnen; Zurück-Taste über einer Rückfrage."""
    @classmethod
    def setUpClass(cls):
        """Liest app.js für alle Tests der Klasse."""
        cls.js = lesen("app.js")

    def test_zurueckkehren(self):
        self.assertIn('api("POST", "/abgleich/jetzt", {automatik: true})', self.js)
        self.assertIn('beimSichtwechsel(() => beimZurueckkommen()); beimZurueckkommen(s); }', self.js)   # Web-Fund 4 (08.12.2026): Start reicht seinen Stand durch
        rumpf = self.js.split("async function beimZurueckkommen(stand = null)")[1].split("\n}\n")[0]
        self.assertNotIn("neuZeichnen", rumpf)

    def test_zurueckkehren_ohne_sync_in_der_demo(self):
        """Design-Prüfung 18.11.2026: In der Demo lehnt der Dienst die Synchronisierung ab (400). Beim Zurückkehren dann nicht synchronisieren, auch solange
        der Demo-Stand noch nicht geladen ist; die Seite hält sich trotzdem aktuell."""
        rumpf = self.js.split("async function beimZurueckkommen(stand = null)")[1].split("\n}\n")[0]
        self.assertIn('if (s.auto && s.passwort && s.sync_eingerichtet && !s.fern && !(DEMO || await api("GET", "/demo")).aktiv) { s = null; syncSymbol(', rumpf)
        self.assertIn("seiteAktuellHalten(s);", rumpf)

    def test_zurueck_taste_ueber_rueckfrage(self):
        self.assertIn('window.addEventListener("hashchange", seiteGewechselt);', self.js)
        self.assertIn("if (blattZuRueck) { const r = blattZuRueck; blattZuRueck = null; r(); }\n  blattZuOhneFrage(); seiteImVerlauf();", self.js)

    def test_demo_texte(self):
        self.assertIn("zufälligen Beispieltagen, passend zu deinen Regeln", self.js)
        self.assertNotIn("mit Arbeitszeiten, Urlaub, Gleittagen und Wochenendarbeit", self.js)


class SyncMitServerAnmeldung(unittest.TestCase):
    """Auftrag 18.11.2026: Desktop und Android synchronisieren auch mit einem Server hinter dem Anmeldedienst. Die Person trägt Adresse, Benutzername
    und Passwort einmal ein; das Gerät bekommt einen Schlüssel. Hinter dem Anmeldedienst verwaltet die Person ihre Geräte, der Admin sieht deren Zahl."""
    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    def stueck(self, kopf):
        """Liefert den Abschnitt von app.js ab dem Kopf bis zum Ende der Funktion."""
        f = self.js[self.js.index(kopf):]
        return f[:f.index("\n}\n")]

    def test_felder_nur_am_desktop_und_android(self):
        self.assertIn('const lokal = desktop || s.plattform === "android";', self.stueck("async function syncKarte("))
        self.assertIn("lokal && [!!s.server, syncServerKarte(s)]", self.stueck("function syncOrte("))   # U10: Speicherorte aus syncOrte
        k = self.stueck("function syncServerKarte(")
        self.assertIn('<label for="sync-s-benutzer">', k)
        self.assertIn('id="sync-s-benutzer"', k)
        self.assertIn('autocomplete="username"', k)
        self.assertIn('type="password" id="sync-s-passwort"', k)
        self.assertIn("esc(anm.geraet)", k)
        self.assertIn('kl("syncServerAbmelden")', k)

    def test_senden_mit_benutzer_und_passwort(self):
        f = self.stueck("function syncServer(")
        self.assertIn('"/abgleich"', f)
        self.assertIn("benutzer", f)
        self.assertIn('$("#sync-s-passwort")', f)
        self.assertIn('"/abgleich/server-abmelden"', self.stueck("async function syncServerAbmelden("))

    def test_fehlertexte_je_fehler(self):
        k = self.js[self.js.index("const SERVER_ANMELDUNG_FEHLER = {"):][:1500]
        for schluessel in ("anmeldung:", '"geraet-ungueltig":', "gesperrt:", "zertifikat:"):
            self.assertIn(schluessel, k)
        self.assertIn("meldung(SERVER_ANMELDUNG_FEHLER[", self.stueck("function syncServerKarte("))

    def test_wolke_bei_jedem_eingerichteten_sync(self):
        """Zusatzauftrag: Am Desktop mit GitHub oder eigenem Server blieb die Wolke versteckt (nur ziel.eingerichtet zählte)."""
        e = self.stueck("function syncEingerichtet(")
        for feld in ("s.ziel?.eingerichtet", "s.server", "s.freigabe", "s.github"):
            self.assertIn(feld, e)
        w = self.stueck("function syncSymbol(")
        self.assertIn("syncEingerichtet(s)", w)
        self.assertIn("!s.fern", w)
        self.assertIn("s.server_anmeldung?.fehler", self.stueck("function wolkeFaerben("))
        self.assertIn("syncEingerichtet(s)", self.stueck("async function syncKarte("))

    def test_meine_geraete_hinter_dem_anmeldedienst(self):
        k = self.stueck("async function geraeteKarte(")
        self.assertIn("if (!PERSON) return", k)
        self.assertIn('fetch("anmeldedienst/sitzungen"', k)                  # Z5: Browser und Apps in einer Liste
        self.assertIn("esc(titel)", self.stueck("function sitzungZeile("))
        self.assertIn("meldung(", k)                                      # Fehler sichtbar, nicht still leer
        self.assertIn("leerHtml(GERAETE_KEINS)", k)
        self.assertIn("In der Windows- oder Android-App unter Daten → Synchronisieren", self.stueck("const GERAETE_KEINS ="))   # meint die App, nicht den Weg am Server
        self.assertNotIn('weg("sync")', k)
        self.assertIn("await geraeteKarte()", self.stueck("async function einstGeraete("))
        f = self.stueck("async function geraetEntfernen(")
        self.assertIn('"anmeldedienst/sitzung-beenden"', f)
        self.assertIn('"anmeldedienst/sitzungen-beenden"', self.stueck("async function ueberallAbmelden("))
        self.assertIn("frage(", self.stueck("async function ueberallAbmelden("))
        self.assertIn("frage(", f)

    def test_geraetezahl_in_der_admin_karte(self):
        self.assertIn("Number(p.geraete)", self.stueck("async function adminKarte("))

    def test_hilfe_zur_anmeldung(self):
        self.assertIn("Synchronisieren mit einem Server mit Anmeldung", alle_skripte())
        self.assertNotIn("home" + ".arpa", self.js)


class SeitenleistePasstInsFenster(unittest.TestCase):
    """Auftrag 18.11.2026: Am Rechner (Web-Design ab 700 px) passt das Seitenmenü in jede Fensterhöhe ab 600 px, ohne zu rollen.
    Die Einträge teilen sich die freie Höhe (Flex-Spalte, schrumpfen bis zur Mindesthöhe), Schrift nie unter 12 px. Gemessen wird in
    pruef_design.mjs (Zustand „leiste/passt“ bei 1280 und 1920 px Breite, 600 bis 1080 px Höhe)."""
    def setUp(self):
        """Liest den Block „Seitenleiste passt ins Fenster“ aus style.css."""
        css = lesen("style.css")
        self.block = css[css.index("/* Seitenleiste passt ins Fenster"):]
        self.block = self.block[:self.block.index("\n}\n")]

    def test_nur_rechner_nicht_handy(self):
        self.assertIn("@media (min-width:700px)", self.block)
        self.assertNotIn("data-design=handy", self.block)

    def test_eintraege_teilen_sich_die_hoehe(self):
        self.assertIn("body[data-design=web] #seitennav{flex:1 1 auto;min-height:0", self.block)
        self.assertRegex(self.block, r"#seitennav :is\(a,button\)\{flex:0 1 \d+px;min-height:(2[2-9]|3\d)px")

    def test_schrift_mindestens_12_px(self):
        for groesse in re.findall(r"font-size:clamp\((\d+)px", self.block):
            self.assertGreaterEqual(int(groesse), 12)                     # Gruppen-Überschriften gibt es seit Runde 2.8 nicht mehr (design.md F-S1)

    def test_messung_in_der_design_pruefung(self):
        mjs = design_pruefung()
        self.assertIn('"leiste/passt"', mjs)
        for hoehe in (600, 720, 800, 900, 1080):
            self.assertIn(str(hoehe), mjs[mjs.index("// Seitenleiste am Rechner"):][:600])


class SichernBandMitSync(unittest.TestCase):
    """Entscheidung des Entwicklers 29.11.2026: Band „Seit … Tagen nicht gesichert“ der Web-App ohne Server erst ab der Grenze der Regel
    zutun_sicherung_tage (wirksame Zahl aus GET /konfig, 0 = 60, wie die Karte „Zu tun“; Audit 2, N2) und gar nicht, wenn Synchronisieren
    eingerichtet ist (Maßstab des Kerns, Feld sync_eingerichtet im Stand der Synchronisierung)."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        from daten import konfig
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def band(self, tage, sync: bool = False, stand: dict | None = None) -> str:
        """HTML des Bands bei tage Tagen seit der Sicherung (None = nie); stand: Stand der Synchronisierung für sicherungSyncMerken.
        KONFIG wie nach GET /konfig (konfig.uebersicht, wirksame Regeln des Kerns)."""
        from daten import konfig
        vorab = (f"let PLATTFORM = 'browser', DEMO = {{aktiv: false, leer: false}}, ZUTUN_IDS = [], SYNC_EINGERICHTET = {json.dumps(sync)};"
                 f" let KONFIG = {json.dumps(konfig.uebersicht()['werte'])};"
                 f" const tageSeitSicherung = () => {json.dumps(tage)}, seitenName = () => 'woche', modulAn = () => true, $ = () => null;")
        aufruf = f"(sicherungSyncMerken({json.dumps(stand)}), sichernBand())"
        return js_ausfuehren(("zutunSicherungTage", "sichernFaellig", "sicherungSyncMerken", "sichernBand"), vorab, aufruf)

    def test_grenze_60_tage(self):
        self.assertEqual(self.band(59), "")
        self.assertIn("Seit 60 Tagen nicht gesichert", self.band(60))
        self.assertIn("Noch nie gesichert", self.band(None))

    def test_grenze_folgt_der_regel(self):
        # gleiche Gelb-Grenze wie zutun (konfig.sicherung_tage): Regel 14 erinnert ab 14 Tagen, 365 erst ab 365, 1 schon nach einem Tag
        from daten import konfig
        for regel, vorher, ab in ((14, 13, 14), (365, 364, 365), (1, 0, 1)):
            with self.subTest(regel=regel):
                konfig.aendern({"zutun_sicherung_tage": regel}, "rueckwirkend")
                self.assertEqual(self.band(vorher), "")
                self.assertIn(f"Seit {ab} Tagen nicht gesichert", self.band(ab))

    def test_rot_ab_der_rot_grenze(self):
        # Rot-Grenze aus GET /konfig (konfig.sicherung_rot_tage): ab Werk 180, bei Regel 70 das Dreifache 210; „Noch nie“ ohne Alter bleibt gelb
        from daten import konfig
        rot = lambda html: 'class="demo-band rot"' in html                # noqa: E731
        self.assertEqual((rot(self.band(179)), rot(self.band(180)), rot(self.band(None))), (False, True, False))
        konfig.aendern({"zutun_sicherung_tage": 70}, "rueckwirkend")
        self.assertEqual((rot(self.band(209)), rot(self.band(210))), (False, True))

    def test_mit_sync_kein_band(self):
        self.assertEqual(self.band(None, sync=True), "")
        self.assertEqual(self.band(400, stand={"sync_eingerichtet": True}), "")

    def test_ohne_angabe_bleibt_die_erinnerung(self):
        """Ein Stand ohne das Feld (Fehler, ältere Antwort) schaltet die Erinnerung nicht still ab."""
        self.assertIn("Noch nie gesichert", self.band(None, stand={}))
        self.assertIn("Noch nie gesichert", self.band(None, sync=True, stand={"sync_eingerichtet": False}))


class SyncWolkeJeZiel(unittest.TestCase):
    """Audit 2, Runde 2: Schlug der letzte Sync eines Ziels fehl (fehler_ziele, Text fehler_text vom Dienst), ist die Wolke rot und nennt das Ziel,
    auch wenn der letzte Sync eines anderen Ziels gelang; die Seite Synchronisieren zeigt denselben Text."""

    def wolke(self, stand: dict) -> dict:
        """Zustand der Wolke nach syncSymbol(stand): {rot, ok, titel}."""
        vorab = ("let AB_ROT = false, STAFFEL = []; const klassen = new Set();"
                 " const b = {hidden: false, innerHTML: '', title: '', classList: {toggle: (c, an) => an ? klassen.add(c) : klassen.delete(c)}, setAttribute() {}};"
                 " const $ = () => b, mitAblageFehler = s => s, sicherungSyncMerken = () => {}, syncModulPruefen = () => {}, modulAn = () => true, sym = () => '',"
                 " zeitpunktText = z => z; const PLATTFORM = 'desktop', NETZ = false, autoLokal = () => true, SERVER_ANMELDUNG_FEHLER = {};"
                 " const SYNC_WARTET_MS = 900000, WOLKE_RUHE_MS = 60000; let WOLKE = null, SICHTBAR_SEIT = 0;")
        return js_ausfuehren(("syncEingerichtet", "syncRot", "syncWartet", "syncAutoAn", "syncSymbol", "wolkeFaerben"), vorab,
                             f"(syncSymbol({json.dumps(stand)}), {{rot: AB_ROT, ok: klassen.has('sync-ok'), gelb: klassen.has('sync-alt'), titel: b.title}})")

    GRUND = {"ziel": {"eingerichtet": True}, "github": {"repo": "konto/repo"}, "letzter": {"ok": True, "zeit": "2031-01-01T08:05:00"}, "konflikte": []}

    def test_fehler_bei_github_trotz_erfolg_am_ordner(self):
        w = self.wolke({**self.GRUND, "fehler_ziele": [{"ziel": "github", "zeit": "2031-01-01T08:00:00", "wiederholen": False}],
                        "fehler_text": "Das letzte Synchronisieren mit GitHub ist fehlgeschlagen."})
        self.assertEqual((w["rot"], w["ok"]), (True, False))
        self.assertIn("GitHub", w["titel"])

    def test_ohne_fehler_gruen(self):
        w = self.wolke({**self.GRUND, "fehler_ziele": []})
        self.assertEqual((w["rot"], w["ok"]), (False, True))

    def test_alter_lauf_gelb_nur_mit_automatik(self):
        """20.12.2026: Letzter Sync lange her und Automatik an: gelb „wartet“ (nicht grün); Automatik aus: grün; Fehler bleibt rot, nicht gelb."""
        alt = {**self.GRUND, "letzter": {"ok": True, "zeit": "2001-01-01T08:05:00"}, "fehler_ziele": []}
        w = self.wolke({**alt, "auto": True})
        self.assertEqual((w["rot"], w["ok"], w["gelb"]), (False, False, True))
        self.assertIn("wartet auf den nächsten Sync", w["titel"])
        self.assertEqual((self.wolke(alt)["ok"], self.wolke(alt)["gelb"]), (True, False))
        rot = self.wolke({**alt, "auto": True, "letzter": {"ok": False, "zeit": "2001-01-01T08:05:00"}})
        self.assertEqual((rot["rot"], rot["gelb"]), (True, False))

    def test_seite_zeigt_den_text(self):
        karte = block(lesen("app.js"), "async function syncKarte(")
        self.assertIn("${s.fehler_text ? meldung(s.fehler_text) : \"\"}", karte)


class ZuTunKarte(unittest.TestCase):
    """Auftrag 18.11.2026: Karte „Zu tun“ ganz oben auf der Übersicht (GET /api/zutun). Die Attest-Warnung steht nur noch dort."""
    def setUp(self):
        """Liest app.js und daraus die Funktion seiteStart."""
        self.js = lesen("app.js")
        self.start = self.js[self.js.index("async function seiteStart()"):]
        self.start = self.start[:self.start.index("\n}\n")]

    def test_laedt_zutun_und_fehler_nimmt_nur_die_karte_weg(self):
        self.assertIn('api("GET", "/zutun', self.js)
        self.assertRegex(self.js, r'api\("GET", "/zutun[^;]*\.catch\(\(\) => null\)')
        self.assertIn("zutunKarte(", self.start)
        self.assertLess(self.start.index("jahr: "), self.start.index("zutun: zutunKarte(hinweise, "))   # ab Werk unter Heute und Quote (aufbau.md 6)
        self.assertLess(self.start.index("${heuteOben}"), self.start.index("${uebersichtReihe(teile, stand)}"))

    def test_attest_nicht_mehr_doppelt(self):
        self.assertNotIn("attest_fehlt", self.start)

    def test_keine_doppelte_anzeige_neben_der_karte(self):
        self.assertNotIn("quoteInKarte", self.start)       # keine Warnkarte mehr neben „Zu tun“ (Auftrag 29.11.2026: Monat und Jahr sagen die Quote-Ampeln)
        band = self.js[self.js.index("function sichernBand()"):]
        band = band[:band.index(chr(10) + "}" + chr(10))]
        self.assertIn('seitenName() === "start" && ZUTUN_IDS.some(id => String(id).startsWith("sicherung-"))', band)
        self.assertLess(self.js.index("let ZUTUN_IDS = []"), self.js.index("function sichernBand()"))

    def test_daten_vom_server_gepruefte_ausgabe(self):
        karte = self.js[self.js.index("function zutunKarte("):]
        karte = karte[:karte.index("\n}\n")]
        self.assertIn("esc(e.text)", karte)
        knopf = block(self.js, "function zutunKnopf(")
        self.assertIn("zutunKnopf(e, ", karte)
        self.assertIn("esc(e.knopf)", knopf)
        self.assertIn("ZUTUN_ZIEL.test(", knopf)                     # kein javascript: im Link
        self.assertIn("zutunStufe(e.stufe)", karte)
        stufe = block(self.js, "function zutunStufe(")                  # Etikett aus festen Texten, nie aus Serverdaten (D2)
        self.assertIn("ZUTUN_STUFEN", stufe)
        self.assertIn("zutunMehr(e)", karte)
        self.assertIn('e.stufe !== "rot"', block(self.js, "function zutunMehr("))   # rote Einträge ohne „Nicht mehr zeigen“ (Menü „Ausblenden“ seit 05.12.2026)
        self.assertIn('class="sr"', stufe)                              # Stufe auch für den Screenreader

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_knopf_zur_release_seite_nur_fuer_genau_diese_adresse(self):
        """Fund K3-Gegenprüfung: update-da führt zur Release-Seite (update.RELEASE_SEITE) in einem neuen Fenster ohne Opener und Referrer;
        andere fremde Adressen und Skript-Links bekommen weiter keinen Knopf."""
        from daten import update

        def karte(ziel):
            """Liefert das HTML der Zu-tun-Karte mit einem Update-Hinweis auf das Ziel."""
            eintrag = {"id": "update-da", "stufe": "info", "text": "Neu", "knopf": "Zum Download", "ziel": ziel}
            return js_ausfuehren(["ZUTUN_STUFEN", "ZUTUN_ZIEL", "ZUTUN_RELEASE", "ZUTUN_RELEASE_DATEIEN", "ZUTUN_TAG_ISO", "ZUTUN_TAG_WT", "ZUTUN_DRINGEND", "zutunStufe", "zutunTage", "zutunKnopf", "zutunMehr", "zutunGemerkt", "zutunSichtbar", "zutunMitVersion", "zutunErlaubnis", "zutunKarte"],
                                 'const speicher = {l: () => ""};', f"zutunKarte({{eintraege: [{json.dumps(eintrag)}]}})")
        self.assertIn(f'href="{update.RELEASE_SEITE}" target="_blank" rel="noopener noreferrer"', karte(update.RELEASE_SEITE))
        self.assertIn('href="#/hilfe">', karte("#/hilfe"))
        for ziel in update.DOWNLOAD.values():                                  # „Jetzt aktualisieren“ (06.12.2026): genau die Datei der Fassung
            self.assertIn(f'href="{ziel}" target="_blank" rel="noopener noreferrer"', karte(ziel))
        for ziel in ("javascript:alert(1)", "https://boese.example/releases/latest", update.RELEASE_SEITE + "?x", "//github.com/davidsaluda",
                     update.RELEASE_SEITE + "/download/anderes.exe", update.DOWNLOAD["android"] + "?x", update.DOWNLOAD["desktop"] + "/.."):
            self.assertNotIn("<a ", karte(ziel), ziel)

    def test_spaeter_und_nicht_mehr_wandern_mit(self):
        """Seit 16.12.2026 merkt der Dienst die Wahl (POST /api/zutun/ausblenden, Sync); die Oberfläche schreibt keine eigenen Merker mehr."""
        start = block(self.js, "async function zutunAusblenden(")
        self.assertIn('api("POST", "/zutun/ausblenden", {id, art})', start)
        self.assertIn("toastFehler(", start)
        self.assertNotIn("ZUTUN_SPAETER_TAGE", self.js)
        self.assertNotRegex(self.js, r'speicher\.s\("ho_zutun_(spaeter|aus)", JSON')

    def test_modul_regeln_und_hilfe(self):
        self.assertRegex(self.js, r'\["Live-Stand", \[[^\]]*"zutun"')                      # Modul-Gruppe wie der Bereich (Runde 2.5)
        karte = block(self.js, "function hinweiseGruppe(")                                 # U7: Gruppe „Hinweise“ der Karte Regeln
        self.assertIn('stepper("r-zs", zutunSicherungTage(k)', karte)
        self.assertIn('stepper("r-zg", zutunSaldoGrenze(k)', karte)
        speichern = block(self.js, "function regelnFormWerte(") + block(self.js, "function regelnStandard(")
        for regel in ('zutun_sicherung_tage: zahlFeld("#r-zs")', 'zutun_saldo_grenze: zahlFeld("#r-zg")', '$("#r-zs").value = zutunSicherungTage(s)'):
            self.assertIn(regel, speichern)
        self.assertIn('zutun: () => modulAn("zutun")', self.js)                           # Bedingung des Hilfe-Abschnitts (HILFE_GILT, Runde 2.7)

    def test_zustaende_in_der_design_pruefung(self):
        mjs = design_pruefung()
        for name in ('"start/zutun"', '"start/zutun-leer"'):
            self.assertIn(name, mjs)
        self.assertIn("zutunSpaeter|zutunAus", mjs)                    # Rundgang drückt sie nicht (würde spätere Zustände verändern)

    def test_menue_reihenfolge_namen_und_urlaub_mit_planung(self):
        """Vorgaben 18.11.2026: Menü beginnt mit Übersicht, Woche, Monat (Tableiste am Handy unverändert); „Krank & Attest“ heißt „Krankmeldungen“;
        ohne Gleittage heißt „Urlaub & Gleittage“ nur „Urlaub“; die Urlaubsplanung ist ein Abschnitt der Urlaub-Seite (eigener Ladezustand,
        nur mit Modul „planung“), die alte Adresse #/planung führt dorthin."""
        import json as _json
        from daten import konfig
        js = lesen("app.js")
        mjs = design_pruefung()
        gruppen = _json.loads(lesen("bausteine/bereiche.js").split("const BEREICHE = ")[1].split(";")[0])
        self.assertEqual([b for b, _n, _r in gruppen][:2], ["start", "zeit"])
        gruppen_module = _json.loads(js.split("const MODUL_GRUPPEN = ")[1].split(";")[0])
        self.assertEqual([g for g, _m in gruppen_module][:2], ["Live-Stand", "Zeit"])     # Modul-Gruppen wie die Bereiche (Runde 2.5)
        self.assertEqual(gruppen_module[1][1][:2], ["woche", "monat"])
        self.assertNotIn("planung", str(gruppen))
        self.assertNotIn('"planung"', js.split("function menueBlatt")[1].split("\n}\n")[0])
        self.assertNotIn('href="#/planung"', js)
        self.assertIn('planung: "urlaub/planung"', js)                               # Lesezeichen und alte Ziele
        urlaub = js.split("async function seiteUrlaub")[1].split("\n}\n")[0]
        self.assertIn('modulAn("planung")', urlaub)
        self.assertIn('id="planung"', urlaub)
        self.assertIn('class="lade"', urlaub)                                            # Ladezustand nur für diesen Abschnitt
        self.assertIn("seitePlanung()", urlaub)                                         # vorhandene Planung, ohne die doppelte Übersicht
        self.assertNotIn("Krank & Attest", js)
        self.assertIn('krank: "Krankmeldungen"', js)
        self.assertEqual(konfig.MODULE["krank"], "Krankmeldungen")
        self.assertNotIn("Krank & Attest", mjs)
        self.assertNotIn('"planung"', mjs.split("const SEITEN = ")[1].split(";")[0])
        for zustand in ('"urlaub/mit-planung"', '"urlaub/ohne-planung"', '"urlaub/ohne-gleittage"'):
            self.assertIn(zustand, mjs)

    def test_sichtbare_namen_und_aussehen_in_einstellungen(self):
        """Vorgaben 18.11.2026: „Synchronisierung“ heißt „Synchronisieren“, „Regeln & Daten“ heißt „Einstellungen“, „Homeoffice-Nachweis“ heißt
        „Homeoffice-Übersicht“ (ohne Steuer-Bezug), „Darstellung“ ist der Abschnitt „Aussehen“ der Einstellungen (alte Adresse leitet dorthin).
        Interne Schlüssel bleiben; „darstellung“ in gespeicherten Modulen bleibt gültig."""
        from daten import konfig
        js = lesen("app.js")
        mjs = design_pruefung()
        namen = js.split("const NAMEN = ")[1].split("};")[0]
        for teil in ('sync: "Synchronisieren"', 'einstellungen: "Einstellungen"', 'steuer: "Homeoffice-Übersicht"'):
            self.assertIn(teil, namen)
        self.assertNotIn("darstellung:", namen)
        self.assertEqual((konfig.MODULE["abgleich"], konfig.MODULE["nachweis"]), ("Synchronisieren", "Homeoffice-Übersicht"))
        self.assertEqual(konfig.pruefen({"module_aus": ["darstellung"]})["module_aus"], ["darstellung"])   # alte Sicherungen und Sync-Sätze
        self.assertIn("darstellung", konfig.MODULE_OHNE_SCHALTER)
        for alt in ("Regeln & Daten", "Homeoffice-Nachweis", "Krank & Attest", "Darstellung und Handy", "für die Steuer", "<h2>Darstellung</h2>",
                    'ort("System", "Abgleich")', "<h2>Abgleich"):
            self.assertNotIn(alt, js, alt)
        for datei in ("daten/konfig.py", "daten/sync.py", "kern/bericht.py", "ausgabe/dokument.py", "kern/zutun.py", *(n.replace(".", "/") + ".py" for n in apptext.namen())):
            text = lesen(datei, os.path.join(HIER, "..", "app"))
            for alt in ("Regeln & Daten", "Homeoffice-Nachweis"):
                self.assertNotIn(alt, text, (datei, alt))
        self.assertNotIn('"darstellung"', lesen("bausteine/bereiche.js").split("const BEREICHE = ")[1].split(";")[0])
        self.assertNotIn('"darstellung"', js.split("function menueBlatt")[1].split("\n}\n")[0])
        self.assertNotIn("darstellung:", js.split("const SEITEN = ")[1].split("};")[0])
        self.assertIn('darstellung: "einstellungen/aussehen"', js)
        einst = js.split("async function einstAussehen")[1].split("\n}\n")[0]            # Unterseite #/einstellungen/aussehen (Runde 2.5)
        self.assertIn('id="aussehen"', einst)
        self.assertIn("seiteDarstellung()", einst)
        self.assertIn("<h2>Aussehen</h2>", js)
        self.assertIn("Aussehen und Handy", alle_skripte())
        self.assertNotIn('"darstellung"', mjs.split("const SEITEN = ")[1].split(";")[0])
        self.assertIn('"einstellungen/aussehen"', mjs)

    def test_hilfe_verweist_aufs_wiki(self):
        """Auftrag 18.11.2026: oben in der Hilfe ein Link „Ausführliche Anleitung mit Bildern im Wiki“ (neues Fenster, nichts wird geladen)."""
        js = lesen("app.js")
        self.assertIn('const WIKI = "https://github.com/davidsaluda/zeiterfassung-app/wiki";', js)
        hilfe = js.split("function seiteHilfe")[1].split("\n}\n")[0]
        self.assertIn('${wikiLink("Ausführliche Anleitung mit Bildern im Wiki")}', hilfe)
        self.assertIn('${hilfeWikiZeile(s)}</div></details>', js)                     # seit 22.11.2026 je Abschnitt der Link auf seine Wiki-Seite (hilfeAbschnitt)
        self.assertIn('const wikiLink = (text, seite = "", mehr = "") => `<a href="${WIKI}${seite}" target="_blank" rel="noopener"${mehr}>${text}</a>`;', js)

    def test_funde_der_design_pruefung_nach_dem_umbau(self):
        """Design-Prüfung 18.11.2026: __api liefert nur den Status, KONFIG wurde damit undefined und jede folgende Seite brach ab;
        die Vorschau der Planung schrieb nach einem Neuzeichnen in ein verschwundenes Fehlerfeld; der Link der Einstellungen hieß noch „Synchronisierung“."""
        js = lesen("app.js")
        mjs = design_pruefung()
        self.assertNotIn("KONFIG = (await __api(", mjs)                                 # __api liefert nur den Status; Antworten mit Inhalt kommen von api()
        vorschau = js.split("function planVorschau")[1].split("\n}\n")[0]
        self.assertLess(vorschau.index('fehler = $("#pl-fehler")'), vorschau.index("await api("))   # Felder vor dem Warten merken
        self.assertNotIn('$("#pl-fehler").innerHTML', vorschau)
        # Die Vorschau wartet vor dem Abruf; die Prüfung wartet deshalb auf ihr Kennzeichen statt nur auf offene Abrufe
        self.assertIn('removeAttribute("data-fertig")', vorschau)
        self.assertIn("box.dataset.fertig", vorschau)
        self.assertIn('#pl-vorschau:not([data-fertig])', mjs)
        self.assertNotIn(">Abgleich <span>", js)
        self.assertIn('["sync", "Synchronisieren"]', lesen("bausteine/bereiche.js"))       # Reiter im Bereich Daten heißt wie die Seite (Entscheidung des Entwicklers 26.11.2026)

    def test_profilwahl_beim_ersten_start(self):
        """Auftrag 18.11.2026: leere App fragt „Wie arbeitest du?“; die Knöpfe kommen aus der Profil-Liste (Name und Beschreibung, maskiert),
        nach der Wahl verschwindet die Frage. Die Design-Prüfung kennt den Zustand und drückt die Wahl im Rundgang nicht."""
        js = lesen("app.js")
        mjs = design_pruefung()
        self.assertIn("Wie arbeitest du?", alle_skripte())
        karte = js.split("function einrichtungInhalt(")[1].split("\n}\n")[0]          # seit Runde 2.6: Schritt 1 der Karte „Erster Start“
        self.assertIn("filter(x => x.fest && x.aktiv)", js.split("const einrichtungVorlagen")[1].split("\n")[0])
        self.assertIn("${esc(x.name)}", karte)
        self.assertIn("${esc(x.beschreibung", karte)
        self.assertIn('"gew"', karte)                                                   # gewählte Vorlage markiert statt ausgeblendet
        self.assertIn('api("POST", "/profile/wahl", {name})', js)
        self.assertIn("profilWaehlen,", js.split("const AKTIONEN")[1])
        self.assertIn('"leer/start-einrichtung-', mjs)
        self.assertIn("|profilWaehlen|", mjs)
        self.assertNotIn('name: "', mjs.split('"leer/einstellungen-profil-aus"')[1].split("\n")[0])   # Profilname aus der Liste, nicht fest im Skript
        from daten import konfig
        self.assertTrue(all(p["beschreibung"] for p in konfig.PROFILE_FEST.values()))
        self.assertEqual(sum(p["aktiv"] for p in konfig.PROFILE_FEST.values()), 3)     # „Wie arbeitest du?“ mit drei Karten (x.fest && x.aktiv)
        css = lesen("style.css")
        raster = re.search(r"\.profil-wahl\{[^}]*grid-template-columns:repeat\(auto-fit,minmax\((\d+)px", css)
        self.assertTrue(raster and 375 - 2 * 16 < 2 * int(raster[1]), "am Handy (375 px) stehen die Karten untereinander")


class WebtextLiestJedesSkript(unittest.TestCase):
    """tests/webtext.py liest die Oberfläche aus index.html: Ein Skript oder Stil in anderer Schreibweise darf nicht still herausfallen,
    sonst prüft kein Test diese Datei mehr."""

    def index_mit(self, kopf: str) -> str:
        """Ordner mit app.js, style.css und einer index.html, die zusätzlich kopf nennt; liefert den Ordner."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner)
        os.makedirs(os.path.join(ordner, "seiten"))
        for name in ("app.js", "style.css", "seiten/probe.js", "seiten/probe.css"):
            with open(os.path.join(ordner, name), "w", encoding="utf-8") as f:
                f.write("")
        with open(os.path.join(ordner, "index.html"), "w", encoding="utf-8") as f:
            f.write(f'<link rel="stylesheet" href="style.css">\n{kopf}\n<script src="app.js"></script>\n')
        return ordner

    def test_andere_schreibweise_faellt_auf(self):
        """defer, type="module" oder eine andere Reihenfolge der Merkmale: AssertionError statt einer Liste ohne diese Datei."""
        for kopf, liste in (('<script defer src="seiten/probe.js"></script>', skripte),
                            ('<script type="module" src="seiten/probe.js"></script>', skripte),
                            ('<link href="seiten/probe.css" rel="stylesheet">', stile)):
            with self.subTest(kopf=kopf), self.assertRaises(AssertionError):
                liste(self.index_mit(kopf))

    def test_leere_liste_faellt_auch_mit_python_o_auf(self):
        """Eine index.html ohne Skripte meldet sich auch unter python -O; sonst wäre lesen("app.js") leer und jedes assertNotIn grün."""
        ordner = self.index_mit("")
        with open(os.path.join(ordner, "index.html"), "w", encoding="utf-8") as f:
            f.write("<p>ohne Skripte</p>")
        lauf = subprocess.run([sys.executable, "-O", "-c", "import sys, webtext; webtext.skripte(sys.argv[1])", ordner],
                              cwd=HIER, capture_output=True, text=True)       # -O streicht jedes assert: die Prüfung muss trotzdem greifen
        self.assertIn("AssertionError", lauf.stderr)


class WebtextOhneKommentare(unittest.TestCase):
    """webtext.ohne_kommentare: Jahreszahlen in Kommentaren sind erlaubt (Entscheidung des Entwicklers 30.11.2026), Prüfungen auf feste Jahre sehen nur den Code."""

    def test_zeilen_und_blockkommentare_weg_adresse_bleibt(self):
        code = ohne_kommentare('const a = 1;   // Abnahme 30.11.2026\ntry { x(); } catch (e) { /* ohne\nVerbindung 2027 */ }\nconst u = "https://example.org";')
        self.assertNotIn("2026", code)
        self.assertNotIn("2027", code)
        self.assertIn("const a = 1;", code)
        self.assertIn("catch (e) {", code)
        self.assertIn('"https://example.org"', code)


class StatusWortNichtImWert(unittest.TestCase):
    """Bei 375 px bricht „fehlgeschlagen am <Datum>“ im Wert nicht um: das Wort steht in der Beschriftung, der Wert ist nur das Datum."""

    def test_kein_fehlgeschlagen_am_im_quelltext(self):
        for pfad in glob.glob(os.path.join(HIER, "..", "app", "web", "**", "*.js"), recursive=True):
            with open(pfad, encoding="utf-8") as f:
                self.assertNotIn("fehlgeschlagen am", f.read(), pfad)


class FolgejahrZumJahresende(unittest.TestCase):
    """Folgejahr zum Jahresende und Fehler Kind krank (Entscheidungen des Entwicklers vom 24.11.2026): planungsjahre gleich wie im Kern,
    kein Sprung ins Folgejahr beim Seitenwechsel (Auftrag 05.12.2026), Jahr-Leiste unter Einstellungen › Arbeitszeit, Brückentage nur im gezeigten Jahr, Wechsel der Vorgabe Kind krank."""
    TAGE = ("2026-10-31", "2026-11-01", "2026-12-31", "2027-01-01", "2028-02-29")

    def setUp(self):
        """Liest app.js."""
        self.js = lesen("app.js")

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_planungsjahre_wie_im_kern(self):
        from datetime import date
        from kern import zutun
        js = js_ausfuehren(["PLAN_VORLAUF_MONAT", "planungsjahre"], "", f"{json.dumps(self.TAGE)}.map(t => planungsjahre(new Date(t + 'T12:00:00')))")
        self.assertEqual(js, [zutun.planungsjahre(date.fromisoformat(t)) for t in self.TAGE])
        self.assertIn("const PLAN_VORLAUF_MONAT = 11;", self.js)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_adressjahr_deep_link(self):
        """Testdaten-Lauf 30.11.2026: #/jahr/2019 zeigte das laufende Jahr. Jahresseiten nehmen ein Jahr (1970 bis 2200) aus der Adresse, nur beim
        Ankommen über die Adresse (sonst setzte jedes Blättern mit ‹ › das Jahr zurück); „planung“ und Unsinn bleiben ohne Wirkung."""
        faelle = [("jahr", "2019"), ("urlaub", "2028"), ("krank", "2020"), ("steuer", "2024"), ("sondertage", "2025"), ("urlaub", "planung"),
                  ("jahr", "1969"), ("jahr", "2201"), ("jahr", "20x9"), ("monat", "2019"), ("jahr", None)]
        aufruf = "[" + ",".join(f"adressJahr({json.dumps(n)}, {json.dumps(t)})" for n, t in faelle) + "]"
        self.assertEqual(js_ausfuehren(["JAHRESSEITEN", "adressJahr"], "const ZEIT_JAHR_MIN = 1970, ZEIT_JAHR_MAX = 2200;", aufruf),
                         [2019, 2028, 2020, 2024, 2025, None, None, None, None, None, None])
        self.assertIn("if (location.hash !== zeigen.letzte) jahr = adressJahrWahl(name, teile[1], jahr);", self.js)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_adresse_mit_unsinn_zeigt_das_laufende_jahr(self):
        """Durchgang 11, 27.12.2026: #/jahr/abc blieb auf dem zuletzt gezeigten Jahr (etwa 1970); wie Monat und Woche gilt bei Unsinn heute.
        Ohne Teil, „planung“ und Seiten ohne Jahr behalten das gewählte Jahr."""
        faelle = [("jahr", "abc", 1970), ("urlaub", "20x9", 1970), ("krank", "1969", 1970), ("steuer", "2201", 1970), ("jahr", "2019", 1970),
                  ("jahr", None, 2024), ("urlaub", "planung", 2024), ("monat", "abc", 2024)]
        aufruf = "[" + ",".join(f"adressJahrWahl({json.dumps(n)}, {json.dumps(t)}, {j})" for n, t, j in faelle) + "]"
        vorab = "const ZEIT_JAHR_MIN = 1970, ZEIT_JAHR_MAX = 2200; const heute = new Date(2026, 11, 27, 12);"
        self.assertEqual(js_ausfuehren(["JAHRESSEITEN", "adressJahr", "JAHR_PLANUNG", "adressJahrWahl"], vorab, aufruf), [2026, 2026, 2026, 2026, 2019, 2024, 2024, 2024])

    def test_kein_sprung_ins_folgejahr(self):
        """Auftrag 05.12.2026: Urlaub und Sondertage öffnen nicht mehr ab November im Folgejahr; beim Seitenwechsel ändert nur eine Adresse
        mit Jahr (beim Ankommen) das gewählte Jahr, sonst bleibt es."""
        self.assertNotIn("FOLGEJAHR_SEITEN", self.js)
        self.assertNotIn("startJahr", self.js)
        zeigen = block(self.js, "async function zeigen(")
        self.assertEqual(re.findall(r"\bjahr = [^;]*;", zeigen), ["jahr = adressJahrWahl(name, teile[1], jahr);"])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_jahr_bleibt_beim_seitenwechsel(self):
        """Wechsel Urlaub → Jahr → Urlaub im November, Dezember, am 31.12. und 1.1.: Jahr-Leiste und Adresse ohne Jahr lassen das gewählte Jahr stehen;
        #/urlaub/2027 und #/urlaub/2027/planung (Zu tun im Dezember) wählen 2027."""
        vorab = """const knopf = () => { const k = {disabled: false, textContent: ""}; k.classList = {toggle: () => {}}; return k; };
const feld = {"#j-anzeige": knopf(), "#j-vor": knopf(), "#j-heute": knopf()}; const $ = s => feld[s];
const document = {querySelector: () => ({style: {}})}; const ZEIT_JAHR_MIN = 1970, ZEIT_JAHR_MAX = 2200; let heute, jahr;
const wechsel = (d, adressen) => { heute = new Date(d + "T12:00:00"); jahr = heute.getFullYear();
  return adressen.map(a => { const [name, teil] = a.split("/"); jahr = adressJahrWahl(name, teil, jahr); jahrLeiste(name, teil); return jahr; }); };"""
        tage = ("2026-11-01", "2026-12-15", "2026-12-31", "2027-01-01")
        r = js_ausfuehren(["JAHRESSEITEN", "PLAN_VORLAUF_MONAT", "planungsjahre", "adressJahr", "JAHR_PLANUNG", "adressJahrWahl", "jahrLeiste"], vorab,
                          "[" + ",".join(f'wechsel("{t}", ["urlaub", "jahr", "urlaub", "sondertage", "krank", "steuer"])' for t in tage) + ","
                          ' wechsel("2026-12-15", ["urlaub/2027", "jahr", "urlaub"]), wechsel("2026-12-15", ["urlaub/2027/planung", "urlaub/planung"])]')
        self.assertEqual(r, [[2026] * 6, [2026] * 6, [2026] * 6, [2027] * 6, [2027, 2027, 2027], [2027, 2027]])

    def test_planung_mit_jahr_scrollt(self):
        """Zu tun „Urlaub <J+1> planen“ führt nach #/urlaub/<J+1>/planung: die Seite springt auch mit Jahr in der Adresse zu „Urlaub planen“."""
        self.assertIn("urlaubZiel();", block(self.js, "async function seiteUrlaub("))
        self.assertIn('if (ziel === "planung") planenZeigen();', block(self.js, "function urlaubZiel("))
        self.assertIn('const ziel = hashTeile().at(-1);', block(self.js, "function urlaubZiel("))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_heute_knopf_nur_im_laufenden_jahr_hervorgehoben(self):
        """Gate 24.11.2026: Im Folgejahr sah „Heute“ hervorgehoben aus. Hervorgehoben nur beim laufenden Jahr,
        sonst schlicht (bleibt bedienbar, führt zurück); auch unter Einstellungen › Arbeitszeit und vor November."""
        vorab = """const knopf = () => { const k = {disabled: false, textContent: "", aus: false}; k.classList = {toggle: (name, an) => { if (name === "anderes-jahr") k.aus = an; }}; return k; };
const feld = {"#j-anzeige": knopf(), "#j-vor": knopf(), "#j-heute": knopf()}; const $ = s => feld[s];
const document = {querySelector: () => ({style: {}})}; let heute, jahr;
const lauf = (d, j, name, unter) => { heute = new Date(d + "T12:00:00"); jahr = j; jahrLeiste(name, unter); return [jahr, feld["#j-heute"].aus]; };"""
        r = js_ausfuehren(["JAHRESSEITEN", "PLAN_VORLAUF_MONAT", "planungsjahre", "jahrLeiste"], vorab,
                          '[lauf("2026-11-20", 2027, "urlaub"), lauf("2026-11-20", 2026, "urlaub"), lauf("2026-06-01", 2025, "jahr"), lauf("2026-06-01", 2026, "jahr"),'
                          ' lauf("2026-12-31", 2027, "einstellungen", "arbeitszeit"), lauf("2026-11-20", 2026, "einstellungen", "arbeitszeit"), lauf("2027-01-01", 2027, "sondertage")]')
        self.assertEqual(r, [[2027, True], [2026, False], [2025, True], [2026, False], [2027, True], [2026, False], [2027, False]])
        self.assertIn(".jahr .heute-knopf.anderes-jahr", lesen("grundlage.css"))

    def test_jahr_leiste_unter_arbeitszeit(self):
        leiste = block(self.js, "function jahrLeiste(")
        self.assertIn('JAHRESSEITEN.includes(name) || arbeitszeit ? "" : "none"', leiste)
        self.assertIn("planungsjahre(heute).at(-1)", leiste)
        self.assertIn("jahrLeiste(name, teile[1]);", self.js)
        einst = block(self.js, "async function einstArbeitszeit(")
        self.assertIn('jahrLeiste("einstellungen", "arbeitszeit");', einst)
        self.assertIn("folgejahrHinweis() + regelnKarte(", einst)
        hinweis = self.js.split("const folgejahrHinweis = ")[1].split("\n")[0]
        self.assertIn("jahr > planungsjahre(heute)[0]", hinweis)
        self.assertIn("gilt ab 1.1.${jahr}", hinweis)
        self.assertIn('<div class="card" id="folgejahr-hinweis"><p class="hinweis">', hinweis)   # als Karte mit Abstand, nicht lose über „Regeln“ (Prüfbefund 24.11.2026)
        self.assertIn("${LIMIT_WEG}/${jahr}", block(self.js, "function sondertageKarten("))
        self.assertIn("#/einstellungen/arbeitszeit/${jahr}", block(self.js, "async function urlaubKarten("))

    def test_brueckentage_nur_gezeigtes_jahr(self):
        """Brückentage nur für das gezeigte Jahr (Auftrag 05.12.2026): keine Karten je Planungsjahr mehr, keine toten Reste."""
        karte = block(self.js, "function brueckenKarte(")
        self.assertNotIn("brueckenJahre", self.js)
        self.assertNotIn("brueckenKarten", self.js)
        self.assertIn("brueckenKarte(jahr, u.brueckentage)", block(self.js, "async function urlaubKarten("))
        self.assertIn("Keine Brückentage mehr in ${j}.", karte)
        self.assertNotIn("brueckenDaten", self.js)                      # kein Zustand aus dem Zeichnen: die gemerkte Seite ist sonst tot (Debugging 05.12.2026)
        self.assertIn('kl("brueckeEintragen", b.urlaub[0], b.urlaub.at(-1))', block(self.js, "function brueckeZeile("))
        self.assertNotIn("eingebettet", block(self.js, "async function seitePlanung("))
        self.assertNotIn("2026", ohne_kommentare(karte + block(self.js, "function brueckeZeile(")))   # Jahreszahlen in Kommentaren erlaubt

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_kind_krank_wechsel_zieht_zahl_und_satz_nach(self):
        vorab = """const el = {"#kk-dienst": {value: "gesetzlich"}, "#kk-max": {value: "15"}, "#kk-gilt": {textContent: ""}}; const $ = s => el[s];
const KIND_KRANK_EIGEN = "eigen"; let feiertagDaten = {u: {jahr: 2026, kind_krank_dienst: "gesetzlich", kind_krank_max: 15, kind_krank_vorgaben: {gesetzlich: 15, beamte_by: 12}}};
const lauf = d => { el["#kk-dienst"].value = d; kindKrankWahl(); return [el["#kk-max"].value, el["#kk-gilt"].textContent]; };"""
        r = js_ausfuehren(["zahlFeld", "kindKrankText", "kindKrankSatz", "kindKrankWahl", "kindKrankZahl"], vorab,
                          '[lauf("beamte_by"), lauf("gesetzlich"), lauf("eigen"), (el["#kk-dienst"].value = "beamte_by", el["#kk-max"].value = "20", kindKrankZahl(), [el["#kk-dienst"].value, el["#kk-gilt"].textContent])]')
        self.assertEqual(r[0][0], 12)
        self.assertTrue(r[0][1].startswith("Gilt 2026: 12 Tage „Kind krank“ (noch nicht gespeichert)."), r[0][1])
        self.assertEqual(r[1][0], 15)
        self.assertNotIn("noch nicht gespeichert", r[1][1])
        self.assertEqual(r[2][0], 15)                                                   # eigener Wert: die Zahl bleibt stehen
        self.assertIn("noch nicht gespeichert", r[2][1])
        self.assertEqual(r[3][0], "eigen")
        self.assertIn("Gilt 2026: 20 Tage", r[3][1])
        leer = js_ausfuehren(["zahlFeld", "kindKrankText", "kindKrankSatz"], vorab,
                             '(el["#kk-max"].value = "", kindKrankSatz(), el["#kk-gilt"].textContent)')
        self.assertIn("Gilt 2026: 15 Tage „Kind krank“.", leer)                         # leeres Feld: kein Satz mit Lücke
        self.assertIn('"kk-dienst": ["change", kindKrankWahl]', block(self.js, "async function einstArbeitszeit("))


@unittest.skipIf(importlib.util.find_spec("pruef_design") is None, "pruef_design.py fehlt (Weitergabe-Kopie)")
class PruefBau(unittest.TestCase):
    """web_bauen.py --pruefbau (Befund 30.11.2026): Ein Bau nur zum Prüfen (etwa des Pyodide-Kerns in eine Wegwerf-Ablage) startete vorher
    jedes Mal die volle Suite und die Design-Prüfung. Mit dem Schalter baut er ohne beide; ohne ihn bleiben beide Pflicht."""

    def bauen(self, *argumente):
        """main mit ersetztem Bau und ersetzten Prüfungen. -> (tests_laufen.vor_dem_bau, pruef_design.vor_dem_bau, Ausgabe, Ziel)"""
        import contextlib
        import pruef_design
        import tests_laufen
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(web_bauen, "bauen", return_value={"a": b"x"}) as bau, \
                mock.patch.object(tests_laufen, "vor_dem_bau") as tests, mock.patch.object(pruef_design, "vor_dem_bau") as design, \
                contextlib.redirect_stdout(io.StringIO()) as aus:
            web_bauen.main([*argumente, tmp])
            return tests, design, aus.getvalue(), bau.call_args.args[0] == os.path.abspath(tmp)

    def test_pruefbau_ohne_suite_und_design(self):
        """--pruefbau mit Ziel: gebaut, ohne volle Suite und Design-Prüfung."""
        tests, design, aus, ziel = self.bauen(web_bauen.PRUEF_BAU)
        tests.assert_not_called()
        design.assert_not_called()
        self.assertTrue(ziel)
        self.assertIn("Prüf-Bau", aus)

    def test_pruefbau_nur_mit_ziel(self):
        """Ein Prüf-Bau ohne ausdrückliches Ziel bräche dist/web (die Auslieferung) ungeprüft um: abgelehnt, nichts gebaut."""
        with mock.patch.object(web_bauen, "bauen") as bau, self.assertRaises(SystemExit):
            web_bauen.main([web_bauen.PRUEF_BAU])
        bau.assert_not_called()

    def test_pruefbau_nie_nach_dist_web(self):
        """Auch ausdrücklich genannt baut ein Prüf-Bau nie nach dist/web oder darunter (die Auslieferung bliebe ungeprüft)."""
        dist = os.path.join(web_bauen.QUELLE, "dist", "web")
        for ziel in (dist, os.path.join(dist, "unter"), dist.upper() if os.name == "nt" else dist):
            with self.subTest(ziel=ziel), mock.patch.object(web_bauen, "bauen") as bau, self.assertRaises(SystemExit):
                web_bauen.main([web_bauen.PRUEF_BAU, ziel])
            bau.assert_not_called()

    def test_ohne_schalter_beide_pruefungen(self):
        """Ohne Schalter laufen beide Prüfungen vor dem Bau."""
        tests, design, aus, ziel = self.bauen()
        tests.assert_called_once_with()
        design.assert_called_once_with()
        self.assertTrue(ziel)


class LagerVorbereiten(unittest.TestCase):
    """web_bauen.py --lager (Release-Vorbereitung, Befund 30.11.2026): Das Archiv des eigenen Kerns lag nur außerhalb von build/, das Lager hatte
    noch den offiziellen Kern, der Release-Bau brach an den Summen ab. --lager legt das Archiv aus PYODIDE_EIGENER_KERN nach build/ (nur mit
    stimmender SHA-256) und füllt das Lager über pyodide_holen (tauscht die alten Kern-Dateien, prüft alle Summen)."""

    ARCHIV = b"eigener-kern-attrappe"

    def setUp(self):
        """Wegwerf-Quelle als QUELLE, ein Archiv mit bekannter Summe, pyodide_holen ersetzt."""
        self.quelle = self.enterContext(tempfile.TemporaryDirectory())
        self.archiv = os.path.join(self.enterContext(tempfile.TemporaryDirectory()), "kern.tar.bz2")
        with open(self.archiv, "wb") as f:
            f.write(self.ARCHIV)
        self.enterContext(mock.patch.object(web_bauen, "QUELLE", self.quelle))
        self.enterContext(mock.patch.object(web_bauen, "EIGENER_KERN", ("kern.tar.bz2", web_bauen._summe(self.ARCHIV))))
        self.holen = self.enterContext(mock.patch.object(web_bauen, "pyodide_holen"))
        self.enterContext(mock.patch.dict(os.environ))
        os.environ.pop(web_bauen.EIGENER_KERN_ORT, None)

    def vorbereiten(self):
        """main([LAGER_SCHALTER]). -> Ausgabe"""
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            web_bauen.main([web_bauen.LAGER_SCHALTER])
        return aus.getvalue()

    def test_archiv_aus_der_umgebung_nach_build(self):
        """Archiv aus PYODIDE_EIGENER_KERN liegt danach unverändert unter build/, das Lager wird gefüllt."""
        os.environ[web_bauen.EIGENER_KERN_ORT] = self.archiv
        aus = self.vorbereiten()
        with open(os.path.join(self.quelle, "build", "kern.tar.bz2"), "rb") as f:
            self.assertEqual(self.ARCHIV, f.read())
        self.holen.assert_called_once_with(os.path.join(self.quelle, "build", "pyodide-" + web_bauen.PYODIDE))
        self.assertIn(web_bauen.LAGER_BEREIT, aus)

    def test_falsche_summe_nichts_kopiert(self):
        """Falsche SHA-256: Abbruch, nichts unter build/, Lager unberührt."""
        with open(self.archiv, "wb") as f:
            f.write(b"anderer Inhalt")
        os.environ[web_bauen.EIGENER_KERN_ORT] = self.archiv
        with self.assertRaises(SystemExit) as fehler:
            self.vorbereiten()
        self.assertIn("Prüfsumme", str(fehler.exception))
        self.assertFalse(os.path.exists(os.path.join(self.quelle, "build", "kern.tar.bz2")))
        self.holen.assert_not_called()

    def test_ohne_umgebung_nimmt_build(self):
        """Ohne PYODIDE_EIGENER_KERN gilt das Archiv unter build/ (pyodide_holen liest es dort); kein Kopieren."""
        aus = self.vorbereiten()
        self.holen.assert_called_once()
        self.assertIn(web_bauen.LAGER_BEREIT, aus)
