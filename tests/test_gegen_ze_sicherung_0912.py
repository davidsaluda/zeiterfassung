# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Sicherung und Sync ordnen“ (Plan 09.12.2026, Team T11: U4, U10, U21), unabhängig vom Bauteam geschrieben.

Geprüft wird nur sichtbares Verhalten, nicht die Namen, die das Bauteam wählt:
- U4: Seite Sicherung in drei Abschnitten Sichern, Wiederherstellen, Prüfen; eine Dateiwahl für .db und .zsich; „App prüfen“ nicht als eigene Karte;
  Texte und Rückfragen zum Wiederherstellen wortgleich; gleiche Wörter in allen Fassungen.
- U10: eingerichtetes Synchronisieren: Statuszeile mit „Jetzt synchronisieren“ zuerst, Wegeliste und nicht aktive Speicherorte im Aufklapper
  „Anderen Speicherort einrichten“, die aktive Karte darüber.
- U21: „Pause“ gilt auch auf einem anderen Gerät (GET /api/stempel zeigt sie nach dem Stopp mit als_pause), die Meldung „Pause nicht beendet“
  nur ohne spätere Buchung am Tag der Pause; das Sync-Format bleibt gleich. Grenzfälle: Jahreswechsel, Schalttag, Feiertag, 0 Minuten, Mitternacht.
Die Oberfläche läuft als ganzes Bündel in Node mit einer kleinen Attrappe für das DOM; Daten nur aus Wegwerf-Datenbanken."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import http.client
from datetime import date, datetime, time, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from webtext import lesen  # noqa: E402
from testhilfen import node_json  # noqa: E402
import vorlage  # noqa: E402
from daten import konfig, rueckgaengig, stempel, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from routen import routen_zeiten as rz  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")

# ---- Attrappe für das Bündel in Node -------------------------------------------------------------------------------------------------
# DOM: Elemente nur über „#id“; ein Element gibt es, wenn seine id im zusammengesetzten HTML steht (Seite plus alles, was die Seite per
# innerHTML in ihre Platzhalter schreibt). Netz, Zeitgeber und Bilder sind beim Laden stumm, damit der Start der App nichts zeichnet.
VORSPANN = r"""
const _setTimeout = setTimeout, _fetch = fetch;
const tief = () => new Proxy(function () {}, {get: (t, k) => k === Symbol.toPrimitive ? () => "" : k === Symbol.iterator ? function* () {} : k === "then" ? undefined : tief(),
  apply: () => tief(), construct: () => tief(), set: () => true});
const ELEM = {}, FEST = ["blatt", "blatt-inh", "huelle", "inhalt", "toast"];
let WURZEL = "", LADEN = true;                     // beim Laden gibt es jedes Element (der Start der App zeichnet ins Leere)
function element(id) {
  if (!ELEM[id]) {
    const z = {id, innerHTML: "", textContent: "", value: "", files: [], dataset: {}, style: {}, options: [], selectedIndex: 0, disabled: false, checked: false,
      classList: {contains: () => false, add() {}, remove() {}, toggle() {}}, querySelector: () => null, querySelectorAll: () => [], setAttribute() {},
      getAttribute: () => null, removeAttribute() {}, addEventListener() {}, focus() {}, remove() {}, appendChild() {}, closest: () => null, click() {},
      davor: "", accept: undefined, before(c) { if (c && typeof c.html === "string") this.davor += c.html; },
      insertBefore(k) { if (!LADEN && k && k.id) { ELEM[k.id] = k; WURZEL += `<div id="${k.id}"></div>`; } }};
    ELEM[id] = new Proxy(z, {get: (t, k) => k in t ? t[k] : k === "then" ? undefined : tief()});
  }
  return ELEM[id];
}
// Stelle des schließenden Tags zu tag ab ab (gleichnamige Tags dazwischen zählen mit); ohne Ende die Länge.
function schliessend(html, tag, ab) {
  const re = new RegExp(`<(/?)${tag}\\b[^>]*>`, "gi"); re.lastIndex = ab;
  let tiefe = 1, m;
  while ((m = re.exec(html))) { tiefe += m[1] ? -1 : 1; if (!tiefe) return m.index; }
  return html.length;
}
// Seite samt allem, was per innerHTML in Elemente geschrieben wurde: der neue Inhalt ersetzt den alten bis zum schließenden Tag (wie im Browser).
// Dazu wie im Browser: per before() eingefügte Teile vor dem Element und eine als Eigenschaft gesetzte Dateiart (accept) im Tag.
function gesamt(html = WURZEL, stufe = 0) {
  if (stufe > 30) return html;
  const re = /<([a-z0-9]+)\b[^>]*\bid="([^"]+)"[^>]*>/gi;
  let aus = "", i = 0, m;
  while ((m = re.exec(html))) {
    const e = ELEM[m[2]];
    if (!e || !(e.innerHTML || e.davor || e.accept !== undefined)) continue;
    const tag = e.accept === undefined ? m[0] : m[0].replace(/accept="[^"]*"/, `accept="${e.accept}"`);
    const innen = m.index + m[0].length, ende = e.innerHTML ? schliessend(html, m[1], innen) : innen;
    aus += html.slice(i, m.index) + gesamt(e.davor, stufe + 1) + tag + (e.innerHTML ? gesamt(e.innerHTML, stufe + 1) : ""); i = ende; re.lastIndex = ende;
  }
  return aus + html.slice(i);
}
const dokument = {currentScript: null, body: {children: [], dataset: {}}, querySelectorAll: () => [], createElement: n => n === "template" ? {innerHTML: "", get content() { return {html: this.innerHTML, children: []}; }} : element("neu-" + Object.keys(ELEM).length),
  querySelector(s) { const m = /^#([\w-]+)$/.exec(s); if (!m) return null; return LADEN || FEST.includes(m[1]) || gesamt().includes(`id="${m[1]}"`) ? element(m[1]) : null; }};
dokument.getElementById = id => dokument.querySelector("#" + id); dokument.createTreeWalker = () => ({nextNode: () => null});
globalThis.NodeFilter = {SHOW_TEXT: 4, SHOW_ELEMENT: 1, FILTER_ACCEPT: 1, FILTER_REJECT: 2, FILTER_SKIP: 3};
const LS = {};
globalThis.window = globalThis; globalThis.document = new Proxy(dokument, {get: (t, k) => k in t ? t[k] : tief()});
globalThis.localStorage = {getItem: k => k in LS ? LS[k] : null, setItem: (k, v) => { LS[k] = String(v); }, removeItem: k => { delete LS[k]; }};
globalThis.sessionStorage = {getItem: () => null, setItem() {}, removeItem() {}};
globalThis.location = {hash: "", href: "http://127.0.0.1/", protocol: "http:", host: "127.0.0.1", hostname: "127.0.0.1", pathname: "/", search: "", origin: "http://127.0.0.1"};
for (const n of ["matchMedia", "history", "navigator"]) globalThis[n] = tief();
globalThis.addEventListener = () => {}; globalThis.removeEventListener = () => {};
globalThis.MutationObserver = class { observe() {} disconnect() {} }; globalThis.ResizeObserver = globalThis.MutationObserver;
globalThis.IntersectionObserver = globalThis.MutationObserver; globalThis.Image = class {}; globalThis.requestAnimationFrame = () => 0;
globalThis.fetch = () => new Promise(() => {}); globalThis.setTimeout = () => 0; globalThis.setInterval = () => 0;
"""
# Nach dem Laden: echte Zeitgeber zurück, api aus dem Wörterbuch ANTWORT („GET /pfad“) oder, mit BASIS, vom echten Dienst.
NACHSPANN = r"""
globalThis.setTimeout = _setTimeout; LADEN = false; for (const k in ELEM) delete ELEM[k];
const warten = async () => { for (let i = 0; i < 8; i++) await new Promise(r => _setTimeout(r, 15)); };
const BLATT = []; blatt = h => { BLATT.push(h); WURZEL += h; };
api = async (m, p, b) => {
  if (BASIS) {
    const r = await _fetch(BASIS + "/api" + p, {method: m, headers: {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"}, body: b === undefined ? undefined : JSON.stringify(b)});
    const j = await r.json(); if (!r.ok) throw new Error(j.fehler || "Fehler"); return j;
  }
  const a = ANTWORT[m + " " + p]; if (a === undefined) throw new Error("keine Antwort: " + m + " " + p); return JSON.parse(JSON.stringify(a));
};
"""


def buendel(aufruf: str, vorher: str = "", antwort: dict = None, basis: str = ""):
    """Lädt alle Skripte der Oberfläche über der Attrappe, führt vorher aus und gibt das Ergebnis von aufruf (await erlaubt) als JSON zurück.
    antwort: Antworten von api() je „METHODE /pfad“; basis: Adresse eines echten Dienstes (dann fragt api() ihn). Fehler im Programm: AssertionError."""
    prog = "\n".join([VORSPANN, lesen("app.js"), f"const ANTWORT = {json.dumps(antwort or {})}, BASIS = {json.dumps(basis)};", NACHSPANN, vorher,
                      "(async () => { let r; try { r = {ok: await (" + aufruf + ")}; } catch (e) { r = {fehler: String(e && e.stack || e)}; }"
                      " console.log(JSON.stringify(r)); process.exit(0); })();"])
    r = node_json(prog, letzte_zeile=True)
    if "fehler" in r:
        raise AssertionError("Programm in Node gescheitert: " + r["fehler"][:800])
    return r["ok"]


# ---- Hilfen für HTML ------------------------------------------------------------------------------------------------------------------
UEBERSCHRIFT = re.compile(r"<h([1-4])\b[^>]*>(.*?)</h\1>", re.S)


def ohne_tags(html: str) -> str:
    """Text ohne Tags, Leerraum zusammengefasst."""
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def ueberschriften(html: str) -> list:
    """[(Stelle, Text)] aller Überschriften h1 bis h4 in Reihenfolge."""
    return [(m.start(), ohne_tags(m[2])) for m in UEBERSCHRIFT.finditer(html)]


def stelle(html: str, text: str) -> int:
    """Stelle der ersten Überschrift mit genau diesem Text; -1, wenn es keine gibt."""
    return next((s for s, t in ueberschriften(html) if t == text), -1)


def aufklapper(html: str, zusammenfassung: str) -> tuple:
    """(Anfang, Ende) des ersten <details>, dessen <summary> zusammenfassung enthält, samt verschachtelter details; (-1, -1), wenn es fehlt."""
    for m in re.finditer(r"<details\b[^>]*>\s*<summary\b[^>]*>(.*?)</summary>", html, re.S):
        if zusammenfassung in ohne_tags(m[1]):
            tiefe, i = 0, m.start()
            for t in re.finditer(r"<(/?)details\b", html[m.start():]):
                tiefe += -1 if t[1] else 1
                if tiefe == 0:
                    return m.start(), m.start() + t.end()
            return m.start(), len(html)
    return -1, -1


def dateiwahlen(html: str) -> list:
    """accept-Werte aller Dateiwahlen (input type=file)."""
    return [re.search(r'accept="([^"]*)"', m[0])[1] if "accept=" in m[0] else "" for m in re.finditer(r"<input\b[^>]*type=\"file\"[^>]*>", html)]


# ---- U4: Seite Sicherung ----------------------------------------------------------------------------------------------------------------
HANDY_STAND = {"ziel": {"eingerichtet": True, "art": "drive", "erreichbar": True}, "letzte": {"zeit": "2026-12-08T22:00:00", "ok": True},
               "geprueft": None, "passwort": True, "auto": True, "rhythmus": "taeglich", "behalten": 7,
               "sicherungen": [{"name": "sicherung-2026-12-08.zsich", "zeit": "2026-12-08T22:00:00", "eigene": True, "bytes": 40960}]}
FASSUNGEN = ("server", "desktop", "android", "browser")
ABSCHNITTE = ["Sichern", "Wiederherstellen", "Prüfen"]


def sicherung_seite(plattform: str, fern: bool = False) -> str:
    """Die ganze Seite Sicherung einer Fassung, wie sie nach dem Laden dasteht (Seite plus nachgeladene Karten), als HTML."""
    antwort = {"GET /sicherung/info": {"plattform": plattform, "davor": None, "nacht_fehler": ""},
               "GET /handysicherung": {**HANDY_STAND, "plattform": plattform}, "GET /papierkorb": {"eintraege": []}}
    vorher = f"PLATTFORM = {json.dumps(plattform)}; FERN = {json.dumps(fern)};"
    return buendel("(async () => { WURZEL = seiteSicherung(); if (window.nachher) window.nachher(); await warten(); return gesamt(); })()", vorher, antwort)


@MIT_NODE
class BuendelLaeuftInNode(unittest.TestCase):
    """Die Attrappe trägt: Scheitert dieser Test, liegt es am Prüfaufbau, nicht an der neuen Ordnung."""

    def test_buendel_laedt_und_kennt_die_seiten(self):
        self.assertEqual(buendel("[typeof seiteSicherung, typeof syncKarte, typeof pauseOffenPruefen, typeof stempelLaden]"), ["function"] * 4)

    def test_sicherung_zeichnet_in_jeder_fassung(self):
        for p in FASSUNGEN:
            with self.subTest(p):
                self.assertIn("Daten prüfen", sicherung_seite(p))


@MIT_NODE
class SicherungInDreiAbschnitten(unittest.TestCase):
    """U4: Abschnitte in der Reihenfolge der Tätigkeit, eine Karte je Tätigkeit, gleiche Wörter in allen Fassungen."""

    @classmethod
    def setUpClass(cls):
        """Die Seite je Fassung einmal zeichnen (Node braucht je Lauf einen Moment)."""
        cls.seiten = {p: sicherung_seite(p) for p in FASSUNGEN}

    def test_abschnitte_in_reihenfolge_der_taetigkeit(self):
        for p, html in self.seiten.items():
            with self.subTest(p):
                stellen = [stelle(html, t) for t in ABSCHNITTE]
                self.assertNotIn(-1, stellen, f"Überschriften {ABSCHNITTE} fehlen, da sind: {[t for _, t in ueberschriften(html)]}")
                self.assertEqual(stellen, sorted(stellen))

    def test_gleiche_abschnitte_in_allen_fassungen(self):
        """Gleiche Wörter in allen Fassungen: dieselben drei Abschnittsnamen, auch in der Fern-Bedienung der Windows-App."""
        for p, html in {**self.seiten, "desktop fern": sicherung_seite("desktop", fern=True)}.items():
            with self.subTest(p):
                stellen = [stelle(html, t) for t in ABSCHNITTE]          # erstes Vorkommen: eine Karte darf wie ihr Abschnitt heißen
                self.assertNotIn(-1, stellen)
                self.assertEqual(stellen, sorted(stellen))

    def test_pruefen_enthaelt_daten_pruefen_und_papierkorb(self):
        for p, html in self.seiten.items():
            with self.subTest(p):
                pruefen = stelle(html, "Prüfen")
                self.assertGreater(pruefen, -1)
                self.assertGreater(html.index('data-klick="datenPruefen"'), pruefen)
                self.assertGreater(stelle(html, "Gelöschte Tage (Papierkorb)"), pruefen)
                self.assertLess(html.index('data-klick="datenPruefen"'), stelle(html, "Gelöschte Tage (Papierkorb)"))

    def test_sichern_kommt_vor_wiederherstellen(self):
        """Herunterladen (Server, Windows) bzw. „Jetzt sichern“ (Handy, Web-App) steht im Abschnitt Sichern."""
        for p, html in self.seiten.items():
            with self.subTest(p):
                sichern, wieder = stelle(html, "Sichern"), stelle(html, "Wiederherstellen")
                self.assertGreater(sichern, -1)
                knoepfe = [html.find(t) for t in ("Sicherung herunterladen", "Jetzt sichern", "Sicherung erstellen")]
                knopf = min(k for k in knoepfe if k > -1)
                self.assertTrue(sichern < knopf < wieder)

    def test_handy_ziel_auto_und_passwort_im_abschnitt_sichern(self):
        """Eine Karte Sichern: Ziel, Automatisch sichern (Android), Passwort, Jetzt sichern – alles vor dem Abschnitt Wiederherstellen."""
        for p in ("android", "browser"):
            html = self.seiten[p]
            with self.subTest(p):
                sichern, wieder = stelle(html, "Sichern"), stelle(html, "Wiederherstellen")
                self.assertGreater(sichern, -1)
                teil = html[sichern:wieder]
                self.assertIn("Ziel", ohne_tags(teil))
                self.assertIn('type="password"', teil)
                if p == "android":
                    self.assertIn("Automatisch sichern", ohne_tags(teil))

    def test_eine_dateiwahl_fuer_db_und_zsich(self):
        """Handy und Web-App: genau eine Dateiwahl, sie nimmt .db und .zsich; Server und Windows: eine Dateiwahl für .db."""
        for p, html in self.seiten.items():
            with self.subTest(p):
                wahlen = dateiwahlen(html)
                self.assertEqual(len(wahlen), 1, wahlen)
                self.assertIn(".db", wahlen[0])
                if p in ("android", "browser"):
                    self.assertIn(".zsich", wahlen[0])

    def test_dateiwahl_und_auswahl_aus_dem_ziel_im_abschnitt_wiederherstellen(self):
        for p, html in self.seiten.items():
            with self.subTest(p):
                wieder, pruefen = stelle(html, "Wiederherstellen"), stelle(html, "Prüfen")
                self.assertTrue(-1 < wieder < pruefen)
                teil = html[wieder:pruefen]
                self.assertIn('type="file"', teil)
                if p in ("android", "browser"):
                    self.assertIn("sicherung-2026-12-08.zsich", teil)        # Auswahl aus dem Ziel

    def test_keine_doppelten_namen_fuer_wiederherstellen(self):
        """„Aus Sicherung wiederherstellen“ und „Aus einer Sicherungsdatei wiederherstellen“ waren für Laien nicht unterscheidbar."""
        for p, html in self.seiten.items():
            with self.subTest(p):
                andere = [t for _, t in ueberschriften(html) if "wiederherstellen" in t.lower() and t != "Wiederherstellen"]
                self.assertEqual(andere, [])

    def test_app_pruefen_keine_eigene_karte(self):
        """„App prüfen“ steht nicht mehr gleichrangig: entweder fort (dann unter Über die App) oder im Aufklapper „Erweitert“."""
        ueber = lesen("seiten/einstellungen_ueber.js")
        for p, html in self.seiten.items():
            with self.subTest(p):
                if 'data-klick="appPruefen"' not in html:
                    self.assertIn('kl("appPruefen")', ueber)
                    continue
                von, bis = aufklapper(html, "Erweitert")
                self.assertTrue(von < html.index('data-klick="appPruefen"') < bis, "App prüfen liegt nicht im Aufklapper „Erweitert“")
                self.assertNotIn("App prüfen", [t for s, t in ueberschriften(html) if not von < s < bis])

    def test_hinweis_zum_wiederherstellen_bleibt(self):
        for p, html in self.seiten.items():
            with self.subTest(p):
                self.assertIn("Ersetzt alle Einträge und Einstellungen", ohne_tags(html))
                self.assertIn("Der jetzige Stand wird vorher automatisch gesichert.", ohne_tags(html))


class RueckfragenWortgleich(unittest.TestCase):
    """U4 ändert nur die Ordnung: Rückfragen und Knöpfe zum Wiederherstellen bleiben Wort für Wort (grün vor und nach dem Umbau)."""

    def setUp(self):
        """Liest den Quelltext von sicherung.js."""
        self.js = lesen("seiten/sicherung.js")

    def test_konstanten_unveraendert(self):
        self.assertIn('const SICHERUNG_ERSETZEN_JA = "Alles ersetzen";', self.js)
        self.assertIn('const WIEDERHERSTELLEN_FOLGEN = "Der jetzige Stand wird vorher gesichert. Mit Synchronisieren gilt dieser Stand danach auf allen Geräten.";',
                      self.js)

    def test_rueckfragen_unveraendert(self):
        self.assertGreaterEqual(self.js.count("Alle Einträge und Einstellungen ersetzen?\\n\\nDatei: „${dateiNameAmStueck(datei.name)}“\\n\\n${WIEDERHERSTELLEN_FOLGEN}"), 1)
        self.assertIn("Alle Einträge und Einstellungen durch die Sicherung vom ${text} ersetzen?\\n\\n${WIEDERHERSTELLEN_FOLGEN}", self.js)
        self.assertEqual(self.js.count("SICHERUNG_ERSETZEN_JA, true)"), self.js.count("${WIEDERHERSTELLEN_FOLGEN}`"))

    def test_grenzen_der_datei_unveraendert(self):
        """Höchstens 5 MB, sonst eine Meldung; ohne Datei eine Meldung (Eingaben prüfen)."""
        self.assertIn("5 * 1024 * 1024", self.js)
        self.assertIn("Die Datei ist zu groß (höchstens 5 MB).", self.js)


@MIT_NODE
class VerweiseAufKartenStimmen(unittest.TestCase):
    """U4: Verweist ein Text auf eine Karte der Seite Sicherung, gibt es sie dort noch (sonst sucht die Person vergeblich)."""

    def test_karte_passwort_der_sicherung(self):
        seiten = [sicherung_seite(p) for p in ("android", "browser")]
        da = any(stelle(h, "Passwort der Sicherung") > -1 for h in seiten)
        for datei in ("darstellung.js", "seiten/sync.js", "seiten/hilfe.js", "grundlage.js"):
            with self.subTest(datei):
                if not da:
                    self.assertNotIn("Karte „Passwort der Sicherung“", lesen(datei))


# ---- U10: Seite Sync nach der Einrichtung ----------------------------------------------------------------------------------------------
def sync_stand(port: int) -> dict:
    """GET /api/abgleich eines frischen Dienstes: die echte Form der Antwort, ohne Annahmen über die Felder."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        c.request("GET", "/api/abgleich")
        return json.loads(c.getresponse().read())
    finally:
        c.close()


def sync_seite(stand: dict) -> str:
    """syncKarte mit diesem Stand, gezeichnet in den Platzhalter #sync-karte; Rückgabe: HTML der Karte(n)."""
    return buendel(f"(async () => {{ WURZEL = '<div id=\"sync-karte\"></div>'; await syncKarte({json.dumps(stand)}); await warten(); return gesamt(); }})()",
                   f"PLATTFORM = {json.dumps(stand['plattform'])}; FERN = false;")


@MIT_NODE
class SyncStatuszeileZuerst(unittest.TestCase):
    """U10: Wer eingerichtet ist, sieht zuerst Stand und „Jetzt synchronisieren“; Einrichtung anderer Wege liegt zugeklappt darunter."""

    @classmethod
    def setUpClass(cls):
        """Frischer Dienst für die echte Form von GET /api/abgleich."""
        vorlage.server_klasse_starten(cls)
        cls.roh = sync_stand(cls.port)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def stand(self, plattform: str, **mehr) -> dict:
        """Eingerichteter Stand: Passwort, zuletzt vor einer Weile erfolgreich, drei Geräte."""
        zuletzt = (datetime.now() - timedelta(minutes=2)).isoformat(timespec="seconds")
        return {**self.roh, "plattform": plattform, "fern": False, "passwort": True, "geraete_aktiv": 3, "konflikte": [],
                "letzter": {"zeit": zuletzt, "ok": True, "geraete": 2, "uebernommen": 0}, **mehr}

    def test_grenze_alt_kommt_von_zutun(self):
        """Nacharbeit R3: Die Ampel nennt „Länger nicht synchronisiert“ ab derselben Grenze wie „Zu tun“; die Oberfläche kennt sie nur aus der Antwort."""
        from kern import zutun
        self.assertEqual(self.roh.get("alt_tage"), zutun.SYNC_ALT_TAGE)
        tag = (datetime.now() - timedelta(days=zutun.SYNC_ALT_TAGE)).date().isoformat()
        html = sync_seite(self.stand("desktop", github={"repo": "konto/name", "privat": True}, letzter={"zeit": f"{tag}T10:00:00", "ok": True, "geraete": 2, "uebernommen": 0}))
        self.assertIn("Länger nicht synchronisiert", html)

    def test_github_eingerichtet_statuszeile_vor_wegeliste(self):
        html = sync_seite(self.stand("desktop", github={"repo": "konto/name", "privat": True}))
        self.assertIn("Jetzt synchronisieren", html)
        wege = html.find("So synchronisiert diese Fassung")
        if wege > -1:
            self.assertLess(html.index("Jetzt synchronisieren"), wege)

    def test_github_eingerichtet_wege_und_andere_orte_im_aufklapper(self):
        html = sync_seite(self.stand("desktop", github={"repo": "konto/name", "privat": True}))
        von, bis = aufklapper(html, "Anderen Speicherort einrichten")
        self.assertGreater(von, -1, "kein Aufklapper „Anderen Speicherort einrichten“")
        for name in ("Cloud-Ordner", "Eigener Server als Speicherort", "Im selben Netz"):
            with self.subTest(name):
                self.assertTrue(von < stelle(html, name) < bis, f"„{name}“ liegt nicht im Aufklapper")
        if "So synchronisiert diese Fassung" in html:
            self.assertTrue(von < html.index("So synchronisiert diese Fassung") < bis)

    def test_aktive_karte_steht_ueber_dem_aufklapper(self):
        html = sync_seite(self.stand("desktop", github={"repo": "konto/name", "privat": True}))
        von, _ = aufklapper(html, "Anderen Speicherort einrichten")
        aktiv = stelle(html, "GitHub als Speicherort")
        self.assertGreater(von, -1)
        self.assertTrue(-1 < aktiv < von, "aktive Karte GitHub steht nicht über dem Aufklapper")
        self.assertIn("Verbindung trennen", html[aktiv:von])

    def test_server_eingerichtet_android_server_karte_aktiv(self):
        """Android mit eigenem Server: dessen Karte oben, GitHub zugeklappt (Adresse nur erfunden, .invalid)."""
        html = sync_seite(self.stand("android", server="https://zeiterfassung.invalid"))
        von, bis = aufklapper(html, "Anderen Speicherort einrichten")
        self.assertGreater(von, -1)
        self.assertTrue(-1 < stelle(html, "Eigener Server als Speicherort") < von)
        if stelle(html, "GitHub als Speicherort") > -1:
            self.assertTrue(von < stelle(html, "GitHub als Speicherort") < bis)

    def test_statuszeile_mit_ampel_und_geraetezahl(self):
        """Die Statuszeile oben nennt Stand (Ampel), „zuletzt“ und die Zahl der Geräte, vor jeder Einrichtung."""
        html = sync_seite(self.stand("desktop", github={"repo": "konto/name", "privat": True}))
        von, _ = aufklapper(html, "Anderen Speicherort einrichten")
        self.assertGreater(von, -1)
        oben = html[:von]
        text = ohne_tags(oben)
        self.assertRegex(oben.lower(), r'ampel|class="[^"]*\b(gruen|gelb|rot)\b')
        self.assertRegex(text, r"\b3\s+Geräte\b|Geräte\D{0,40}\b3\b")             # geraete_aktiv = 3
        self.assertRegex(text, r"vor\s+\d+\s*\w+")                             # zuletzt vor 2 Minuten (relativ, nicht nur das Datum)

    def test_ohne_einrichtung_kein_aufklapper_vor_der_wahl(self):
        """Nicht eingerichtet (frischer Dienst): kein „Anderen Speicherort“ – es gibt noch keinen ersten (grün vor und nach dem Umbau)."""
        html = sync_seite({**self.roh, "plattform": "desktop", "fern": False, "ziel": {"eingerichtet": False}})   # der frische Server ist selbst die Ablage
        self.assertEqual(aufklapper(html, "Anderen Speicherort einrichten"), (-1, -1))

    def test_konflikte_bleiben_sichtbar(self):
        """Konflikte sind eine Entscheidung, nichts zum Aufklappen: die Karte steht nicht im Aufklapper."""
        konflikt = {"art": "tag", "schluessel": "2026-12-09", "titel": "09.12.2026", "neuer": "hier",
                    "hier": {"text": "HO 08:00", "zeit": "2026-12-09T10:00:00"}, "dort": {"text": "Büro 07:00", "zeit": "2026-12-09T09:00:00"}}
        html = sync_seite(self.stand("desktop", github={"repo": "konto/name", "privat": True}, konflikte=[konflikt]))
        von, bis = aufklapper(html, "Anderen Speicherort einrichten")
        k = next(s for s, t in ueberschriften(html) if t.startswith("Konflikte"))
        self.assertFalse(von < k < bis)


# ---- U21: Pause und Weiter über Geräte (Dienst) ---------------------------------------------------------------------------------------
def neue_db(test) -> Db:
    """Wegwerf-Datenbank mit Regeln ab Werk; wird nach dem Test gelöscht."""
    ordner = tempfile.TemporaryDirectory()
    test.addCleanup(ordner.cleanup)
    db = Db(os.path.join(ordner.name, "wegwerf.db"))
    konfig.laden(db)
    return db


def buchen(db, tag: date, von: str, bis: str, als_pause, jetzt: datetime = None) -> dict:
    """Kommen um von, „Pause“ (als_pause) bzw. Gehen um bis am Tag tag; jetzt ab Werk eine Minute nach bis. Rückgabe: Antwort von ausbuchen."""
    ende = jetzt or datetime.combine(tag, time.fromisoformat(bis)) + timedelta(minutes=1)
    rz.einbuchen(db, {"art": "ho", "beginn": von}, datetime.combine(tag, time.fromisoformat(von)))
    b = {"aktion": "stop", "art": "ho", "ende": bis, "pause": None, "freigabe": False}
    if als_pause is not None:
        b["als_pause"] = als_pause
    return rz.ausbuchen(db, b, ende)


def zustand(db, jetzt: datetime) -> str:
    """GET /api/stempel als JSON-Text (sortiert), wie ihn ein anderes Gerät liest."""
    return json.dumps(stempel.status(db, jetzt), sort_keys=True, ensure_ascii=False)


class PauseImStandDesDienstes(unittest.TestCase):
    """U21: Nach „Pause“ (Stopp mit als_pause) zeigt GET /api/stempel die Pause; ein anderes Gerät kann so „Weiter“ anbieten.
    Vergleich immer mit demselben Tag ohne Pause (Gehen), damit kein Feldname vorausgesetzt wird."""

    def vergleich(self, tag: date, von: str, bis: str, jetzt: datetime = None, regeln: dict = None, abschnitt: Abschnitt = None) -> tuple:
        """(Stand nach Pause, Stand nach Gehen) zu jetzt (ab Werk eine Minute nach bis) in zwei Wegwerf-Datenbanken; regeln gelten nur im Speicher,
        abschnitt (Teilzeit, Elternzeit) wird in beiden gespeichert."""
        jetzt = jetzt or datetime.combine(tag, time.fromisoformat(bis)) + timedelta(minutes=1)
        mit, ohne = neue_db(self), neue_db(self)
        for db in (mit, ohne) if abschnitt else ():
            db.abschnitt_speichern(abschnitt)
        if regeln:
            self.addCleanup(konfig.zuruecksetzen)
            konfig.setzen(regeln)
        buchen(mit, tag, von, bis, True, jetzt)
        buchen(ohne, tag, von, bis, None, jetzt)
        return zustand(mit, jetzt), zustand(ohne, jetzt)

    def test_pause_steht_im_stand(self):
        mit, ohne = self.vergleich(date(2026, 12, 9), "08:00", "12:00")
        self.assertNotEqual(mit, ohne, "GET /api/stempel zeigt die Pause nicht")
        self.assertIn("12:00", mit)                                    # Beginn der Pause für „Pause seit 12:00“

    def test_jahreswechsel(self):
        """Pause am 31.12.: am selben Tag sichtbar; am 01.01. trägt der Stand keine Pause von heute."""
        tag = date(2026, 12, 31)
        mit, ohne = self.vergleich(tag, "08:00", "12:00")
        self.assertNotEqual(mit, ohne)
        db = neue_db(self)
        buchen(db, tag, "08:00", "12:00", True)
        self.assertNotIn("2027-01-01", zustand(db, datetime(2027, 1, 1, 0, 5)))

    def test_schalttag(self):
        mit, ohne = self.vergleich(date(2028, 2, 29), "07:30", "11:45")
        self.assertNotEqual(mit, ohne)
        self.assertIn("11:45", mit)

    def test_teilzeit_abschnitt(self):
        """Tag in einem Teilzeit-Abschnitt (20 Stunden, Mo bis Mi): die Pause gilt wie bei voller Zeit."""
        teilzeit = Abschnitt(date(2026, 12, 1), date(2026, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi")
        mit, ohne = self.vergleich(date(2026, 12, 9), "08:00", "10:30", abschnitt=teilzeit)
        self.assertNotEqual(mit, ohne)
        self.assertIn("10:30", mit)

    def test_elternzeit_abschnitt_mit_teilzeit(self):
        """Elternzeit mit Teilzeit (10 Stunden): auch hier ist die Pause im Stand."""
        elternzeit = Abschnitt(date(2027, 1, 1), date(2027, 6, 30), 10.0, "elternzeit")
        mit, ohne = self.vergleich(date(2027, 1, 4), "09:00", "11:00", abschnitt=elternzeit)
        self.assertNotEqual(mit, ohne)

    def test_feiertag(self):
        """1. Weihnachtstag 2026: gebucht wird trotzdem, die Pause gilt wie an jedem Tag."""
        mit, ohne = self.vergleich(date(2026, 12, 25), "09:00", "10:00")
        self.assertNotEqual(mit, ohne)

    def test_pause_um_2359(self):
        mit, ohne = self.vergleich(date(2026, 6, 10), "19:00", "23:59", datetime(2026, 6, 10, 23, 59, 30))
        self.assertNotEqual(mit, ohne)
        self.assertIn("23:59", mit)

    def test_pause_nach_mitternacht(self):
        """Uhr seit 22:00, „Pause“ um 00:30: gebucht wird auf den Tag des Beginns, die Pause gilt von dort."""
        jetzt = datetime(2026, 6, 11, 0, 31)
        mit, ohne = self.vergleich(date(2026, 6, 10), "22:00", "00:30", jetzt, {"stempel_mitternacht": True, "regelzeit_an": False})
        self.assertNotEqual(mit, ohne)

    def test_null_minuten_ohne_absturz(self):
        """Kommen und „Pause“ in derselben Minute: nichts gebucht, kein Fehler, Stand lesbar."""
        db = neue_db(self)
        r = buchen(db, date(2026, 12, 9), "12:00", "12:00", True, datetime(2026, 12, 9, 12, 0, 30))
        self.assertTrue(r.get("leer"))
        self.assertFalse(json.loads(zustand(db, datetime(2026, 12, 9, 12, 1)))["laeuft"])

    def test_nur_echtes_true_zaehlt(self):
        """als_pause wird streng gelesen (Eingaben prüfen): „true“, 1, {} und [] sind kein Pausenmerker."""
        tag, jetzt = date(2026, 12, 9), datetime(2026, 12, 9, 12, 1)
        ohne = neue_db(self)
        buchen(ohne, tag, "08:00", "12:00", None, jetzt)
        for wert in ("true", 1, {}, [], "ja"):
            with self.subTest(wert):
                db = neue_db(self)
                buchen(db, tag, "08:00", "12:00", wert, jetzt)
                self.assertEqual(zustand(db, jetzt), zustand(ohne, jetzt))

    def test_weiter_beendet_die_pause(self):
        """Nach „Weiter“ (Kommen) und späterem Gehen ist keine Pause mehr im Stand."""
        tag, db = date(2026, 12, 9), neue_db(self)
        buchen(db, tag, "08:00", "12:00", True)
        rz.einbuchen(db, {"art": "ho", "beginn": "12:30"}, datetime(2026, 12, 9, 12, 30))
        self.assertNotIn("12:00", zustand(db, datetime(2026, 12, 9, 12, 31)))
        rz.ausbuchen(db, {"aktion": "stop", "art": "ho", "ende": "16:00"}, datetime(2026, 12, 9, 16, 1))
        nachher = zustand(db, datetime(2026, 12, 9, 16, 2))
        self.assertNotIn("12:00", nachher)

    def test_gehen_nach_pause_ueberschreibt_den_merker(self):
        """Pause, Weiter, dann normales Gehen: der Stand gleicht dem eines Tages ganz ohne Pause."""
        tag, jetzt = date(2026, 12, 9), datetime(2026, 12, 9, 16, 2)
        mit, ohne = neue_db(self), neue_db(self)
        for db, als_pause in ((mit, True), (ohne, None)):
            buchen(db, tag, "08:00", "12:00", als_pause)
            buchen(db, tag, "12:30", "16:00", None)
        self.assertEqual(zustand(mit, jetzt), zustand(ohne, jetzt))

    def test_rueckgaengig_der_pause_laesst_die_uhr_weiterlaufen(self):
        """Rückgängig nach „Pause“: die Uhr läuft wieder (wie bei Gehen), keine Pause steht mehr im Stand. Rückgängig rechnet mit der echten Uhr."""
        gestern = date.today() - timedelta(days=1)
        db = neue_db(self)
        r = buchen(db, gestern, "08:00", "12:00", True, datetime.combine(gestern, time(12, 1)))
        rueckgaengig.anwenden(db, r["rueckgaengig"]["id"])
        z = json.loads(zustand(db, datetime.combine(gestern, time(12, 2))))
        self.assertTrue(z["laeuft"])
        self.assertEqual(z["start_text"], "08:00")

    def test_text_nach_pause_unveraendert(self):
        """Rückmeldung bleibt „Pause um … Uhr gebucht“ (gleich lautend wie gehenText in stempeluhr.js)."""
        r = buchen(neue_db(self), date(2026, 12, 9), "08:00", "12:00", True)
        self.assertTrue(r["rueckgaengig"]["text"].startswith("Pause um 12:00 Uhr gebucht"))


class SyncFormatBleibt(unittest.TestCase):
    """U21: Was ein Gerät nach „Pause“ abgibt, gleicht dem nach „Gehen“; seit Sync-Format 13 (16.12.2026) kommt nur der Pause-Merker dazu,
    damit „Weiter“ auf jedem Gerät erscheint."""

    def saetze(self, als_pause) -> list:
        """(art, schluessel, wert) aller Sätze des Sync-Pakets nach einem Tag mit Pause bzw. Gehen um 12:00."""
        db = neue_db(self)
        with mock.patch.object(stempel, "neue_kennung", return_value="0" * 16):   # die Kennung der Uhr ist Zufall je Kommen
            buchen(db, date(2026, 12, 9), "08:00", "12:00", als_pause)
        return [(s["art"], s["schluessel"], s["wert"]) for s in json.loads(sync.paket(db))["saetze"]]

    def test_saetze_gleich_mit_und_ohne_pause(self):
        mit_pause = self.saetze(True)
        self.assertEqual([s for s in mit_pause if s[1] != stempel.PAUSE_META], self.saetze(None))
        self.assertIn(stempel.PAUSE_META, [s[1] for s in mit_pause])

    def test_paket_kennt_keinen_pausenmerker(self):
        self.assertNotIn("als_pause", json.dumps(json.loads(sync.paket(neue_db(self)))))


# ---- U21: Pause und Weiter über Geräte (Oberfläche gegen echten Dienst) ----------------------------------------------------------------
@MIT_NODE
class PauseAufAnderemGeraet(unittest.TestCase):
    """U21 in der Oberfläche: Die Stempeluhr liest den Stand vom echten Dienst (Wegwerf-Datenbank); der lokale Merker dieses Geräts ist leer."""

    def setUp(self):
        """Dienst mit leerer Wegwerf-Datenbank für jeden Test."""
        vorlage.server_starten(self)

    def oberflaeche(self, aufruf: str, merker: dict = None):
        """Bündel gegen den Dienst; merker: Inhalt des lokalen Pausen-Merkers (None: leer, wie auf einem anderen Gerät)."""
        vorher = f"DEMO = {{aktiv: false}}; LS.ho_pause = {json.dumps(json.dumps(merker) if merker else '')};"
        return buendel(aufruf, vorher, basis=f"http://127.0.0.1:{self.port}")

    def test_weiter_auf_anderem_geraet(self):
        jetzt = stempel.jetzt()
        if jetzt.hour < 2 or jetzt.hour >= 23:
            self.skipTest("braucht eine Stunde Platz am selben Tag")
        rz.einbuchen(self.db, {"art": "ho"}, jetzt - timedelta(minutes=60))
        rz.ausbuchen(self.db, {"aktion": "stop", "art": "ho", "pause": None, "freigabe": False, "als_pause": True}, jetzt - timedelta(minutes=30))
        self.assertEqual(self.oberflaeche("stempelLaden().then(() => stempelKnopf(stempelDaten))"), "Weiter")

    def test_ohne_pause_bleibt_kommen(self):
        """Gegenprobe (grün vor und nach dem Umbau): nach normalem Gehen heißt der Knopf „Kommen“."""
        jetzt = stempel.jetzt()
        if jetzt.hour < 2 or jetzt.hour >= 23:
            self.skipTest("braucht eine Stunde Platz am selben Tag")
        rz.einbuchen(self.db, {"art": "ho"}, jetzt - timedelta(minutes=60))
        rz.ausbuchen(self.db, {"aktion": "stop", "art": "ho", "pause": None, "freigabe": False}, jetzt - timedelta(minutes=30))
        self.assertEqual(self.oberflaeche("stempelLaden().then(() => stempelKnopf(stempelDaten))"), "Kommen")

    def test_pause_von_gestern_ist_kein_weiter(self):
        """Pause gestern auf einem anderen Gerät, lokaler Merker leer: heute heißt der Knopf „Kommen“ (Weiter nur für eine Pause von heute)."""
        gestern = date.today() - timedelta(days=1)
        buchen(self.db, gestern, "08:00", "12:00", True)
        self.assertEqual(self.oberflaeche("stempelLaden().then(() => stempelKnopf(stempelDaten))"), "Kommen")

    # „Pause nicht beendet“ (Beim Start, für eine Pause von einem früheren Tag)
    def meldet(self, merker: dict) -> bool:
        """Öffnet pauseOffenPruefen nach dem Laden des Stands (wie beim Start der App) die Meldung „Pause nicht beendet“?"""
        return self.oberflaeche("stempelLaden().then(pauseOffenPruefen).then(() => BLATT.some(h => h.includes('nicht beendet')))", merker)

    def zwei_eintraege(self, tag: date, erster: tuple, zweiter: tuple = None) -> None:
        """Bucht am Tag tag den ersten Eintrag (von, bis) als Pause und, falls gegeben, einen zweiten (von, bis) danach."""
        buchen(self.db, tag, *erster, True)
        if zweiter:
            buchen(self.db, tag, *zweiter, None)

    def test_spaetere_buchung_unterdrueckt_die_meldung(self):
        tag = date(2026, 11, 18)
        self.zwei_eintraege(tag, ("08:00", "12:00"), ("12:30", "16:00"))
        self.assertFalse(self.meldet({"datum": tag.isoformat(), "seit": "12:00", "art": "ho"}))

    def test_ohne_spaetere_buchung_bleibt_die_meldung(self):
        """Gegenprobe (grün vor und nach dem Umbau): nur der Eintrag bis zum Pausenbeginn, dann wurde nie weitergearbeitet."""
        tag = date(2026, 11, 18)
        self.zwei_eintraege(tag, ("08:00", "12:00"))
        self.assertTrue(self.meldet({"datum": tag.isoformat(), "seit": "12:00", "art": "ho"}))

    def test_nur_fruehere_buchung_meldet(self):
        """Ein Eintrag, der vor dem Pausenbeginn endet, ist keine spätere Buchung."""
        tag = date(2026, 11, 18)
        buchen(self.db, tag, "07:00", "09:00", None)
        buchen(self.db, tag, "10:00", "12:00", True)
        self.assertTrue(self.meldet({"datum": tag.isoformat(), "seit": "12:00", "art": "ho"}))

    def test_jahreswechsel_buchung_am_folgetag_zaehlt_nicht(self):
        """Pause am 31.12. um 16:00, gearbeitet erst am 01.01.: für den Tag der Pause gibt es keine spätere Buchung."""
        buchen(self.db, date(2025, 12, 31), "08:00", "16:00", True)
        buchen(self.db, date(2026, 1, 2), "08:00", "12:00", None)
        self.assertTrue(self.meldet({"datum": "2025-12-31", "seit": "16:00", "art": "ho"}))

    def test_jahreswechsel_mit_spaeterer_buchung(self):
        self.zwei_eintraege(date(2025, 12, 31), ("08:00", "12:00"), ("12:45", "14:00"))
        self.assertFalse(self.meldet({"datum": "2025-12-31", "seit": "12:00", "art": "ho"}))

    def test_schalttag_mit_spaeterer_buchung(self):
        self.zwei_eintraege(date(2024, 2, 29), ("08:00", "11:30"), ("12:00", "15:00"))
        self.assertFalse(self.meldet({"datum": "2024-02-29", "seit": "11:30", "art": "dst"}))

    def test_spaete_pause_vor_mitternacht(self):
        """Pause um 19:30, weitergearbeitet bis 19:59 (Regelarbeitszeit ab Werk bis 20:00)."""
        self.zwei_eintraege(date(2026, 6, 10), ("16:00", "19:30"), ("19:40", "19:59"))
        self.assertFalse(self.meldet({"datum": "2026-06-10", "seit": "19:30", "art": "ho"}))


# ---- Routen der Stempeluhr: Schutz bleibt -----------------------------------------------------------------------------------------------
class StempelRouteGeschuetzt(unittest.TestCase):
    """POST /api/stempel mit als_pause: nur mit JSON-Kopf und von der eigenen Seite; Fehler ohne Echo der Eingabe (grün vor und nach dem Umbau)."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Dienst mit leerer Datenbank im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def tearDown(self):
        """Hält eine im Test gestellte Uhr an."""
        self.db.stempel_loeschen()

    def senden(self, daten, kopf=None) -> tuple:
        """POST /api/stempel; ab Werk mit JSON-Kopf. Rückgabe: (Status, Inhalt als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request("POST", "/api/stempel", body=json.dumps(daten).encode(), headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def pause_jetzt(self) -> dict:
        """Stopp-Aufruf „Pause“ mit Ende jetzt."""
        return {"aktion": "stop", "art": "ho", "pause": None, "freigabe": False, "als_pause": True}

    def test_ohne_json_kopf_abgelehnt(self):
        self.db.stempel_setzen("ho", stempel.jetzt() - timedelta(minutes=5))
        status, _ = self.senden(self.pause_jetzt(), {"Content-Type": "text/plain"})
        self.assertGreaterEqual(status, 400)
        self.assertIsNotNone(self.db.stempel_lesen(), "die Uhr wurde trotz Ablehnung angehalten")

    def test_fremde_herkunft_abgelehnt(self):
        self.db.stempel_setzen("ho", stempel.jetzt() - timedelta(minutes=5))
        status, _ = self.senden(self.pause_jetzt(), {"Content-Type": "application/json", "Origin": "https://fremd.invalid"})
        self.assertEqual(status, 403)
        self.assertIsNotNone(self.db.stempel_lesen())
        status, _ = self.senden(self.pause_jetzt(), {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_fehler_ohne_echo_und_ohne_interna(self):
        self.db.stempel_setzen("ho", stempel.jetzt() - timedelta(minutes=5))
        boese = "<img src=x onerror=alert(1)>"
        status, text = self.senden({**self.pause_jetzt(), "ende": boese})
        self.assertEqual(status, 400)
        for teil in ("<img", "onerror", "Traceback", "File \"", "Error"):
            self.assertNotIn(teil, text)

    def test_zu_grosser_inhalt_abgelehnt(self):
        """Grenze 8 MB: ein übergroßer Stopp-Aufruf wird abgelehnt, die Uhr läuft weiter."""
        self.db.stempel_setzen("ho", stempel.jetzt() - timedelta(minutes=5))
        status, text = self.senden({**self.pause_jetzt(), "notiz": "x" * (9 * 1024 * 1024)})
        self.assertGreaterEqual(status, 400)
        self.assertIsNotNone(self.db.stempel_lesen())
        self.assertNotIn("xxxx", text)

    def test_als_pause_als_text_ist_kein_fehler(self):
        """Ein falscher Typ für als_pause bricht nichts ab: gebucht wird wie Gehen."""
        self.db.stempel_setzen("ho", stempel.jetzt() - timedelta(minutes=5))
        status, _ = self.senden({**self.pause_jetzt(), "als_pause": "<b>ja</b>"})
        self.assertEqual(status, 200)
        self.assertIsNone(self.db.stempel_lesen())


if __name__ == "__main__":
    unittest.main()
