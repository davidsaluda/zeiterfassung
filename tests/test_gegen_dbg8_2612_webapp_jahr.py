# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 8, Web-App ohne Server, ein ganzes Jahr in echtem Chrome (nur erfundene Daten, nur lokale Attrappen).

(jahr_a, jahr_b) Zwei Personen (Vollzeit; Teilzeit mit Wechsel mitten im Jahr) buchen Tag für Tag von Januar 2027 bis Januar 2028 über die Schnittstelle des
  Rechenkerns im Browser (Pyodide) mit verstellter Uhr: Stempeluhr, Urlaub, Krank, Dienstbefreiung, Feiertage, beide Zeitumstellungen, Jahreswechsel mit
  laufender Uhr. Derselbe Ablauf läuft gegen den Dienst auf dem Rechner (Python); jede Antwort, jeder Monats- und Jahreswert muss übereinstimmen.
  Davor und danach: Bedienung bei 375 px (Start, Seitenwechsel, Jahr, Urlaub, Export, Sicherung), Zeiten gegen den leeren Bestand, Heap des Rechenkerns
  nach 100, 200, 300 und 400 Schritten.
(wechsel) Die Seite bleibt über Silvester offen, der Tab schläft und wacht am 1. und am 2. Januar auf: Anzeige, Urlaubskonto, Angesparter Urlaub, Zu tun.
(geraete) Das volle Jahr geht über GitHub (Attrappe) an ein zweites Gerät (leerer Speicher), danach gleiche Werte; die Sicherung des einen Geräts auf dem anderen
  wiederhergestellt ergibt dieselben Werte.
Bau, Chrome-Steuerung und Hilfen kommen aus test_gegen_dbg5_2612_webapp.py und test_gegen_dbg7_2612_webapp.py."""
import concurrent.futures
import http.client
import json
import os
import random
import shutil
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg5_2612_webapp import _bauen_zwei, _lauf_zwei  # noqa: E402
from test_gegen_dbg7_2612_webapp import ANFANG_ALT, _treiber as _treiber_dbg7  # noqa: E402
from test_gegen_starthaenger import GRUND  # noqa: E402

BEGINN, ENDE = date(2027, 1, 4), date(2028, 1, 31)
ZONE = "Europe/Berlin"
SAMEN = {"a": 8101, "b": 8102}
LETZTE_MINUTE = 23 * 60                                          # kein Eintrag reicht über den Tag hinaus
DIENSTBEFREIUNG_TAG = "dienstbefreiung_tag"                      # regeln.DIENSTBEFREIUNG
ABGEWIESEN_OK = "Dienstbefreiung nur an Arbeitstagen"             # Stunden an einem Feiertag oder freien Tag: richtig abgelehnt
STEMPEL_URL, TAG_URL, KRANK_URL = "/api/stempel", "/api/tag", "/api/krank"
LESEN_MONATSENDE = ("/api/monat/{j}/{m}", "/api/jahr/{j}", "/api/urlaub/{j}", "/api/gleitzeit", "/api/zutun", "/api/horest/{j}/{m}")
HEAP_NACH = (100, 200, 300, 400)                                  # Schritte (schreibende Aufrufe), nach denen der Heap des Rechenkerns gemessen wird
HEAP_WACHSTUM_MAX = 8 * 2**20                                     # Heap des Rechenkerns (JS) darf zwischen 100 und 400 Schritten nicht stetig wachsen
START_MAX_MS = 20000                                              # Start mit vollem Jahr (leer ca. 4 bis 10 s im Prüf-Chrome)
SEITE_MAX_MS = 8000
DOWNLOAD_MAX_MS = 15000
LAUF_MAX_S = 900
SEITEN = ("#/start", "#/tag/2027-06-15", "#/woche/2027/24", "#/monat/2027/6", "#/jahr/2027", "#/urlaub/2027", "#/krank", "#/export", "#/sync")


def zeit(d: date, minute: int) -> list:
    """Schritt: Uhr stellen auf den Tag d um minute Minuten (Ortszeit)."""
    return ["u", f"{d.isoformat()}T{minute // 60:02d}:{minute % 60:02d}"]


def aufruf(methode: str, pfad: str, daten=None) -> list:
    """Schritt: schreibender Aufruf."""
    return ["a", methode, pfad, daten]


def teilzeit_abschnitte() -> list:
    """Schritte der zweiten Person: Teilzeit mit Wechsel mitten im Jahr (30 Std. Mo bis Do, ab Juli 25 Std. Mo bis Mi, ab Oktober Mo, Do, Fr)."""
    return [aufruf("POST", "/api/abschnitt", {"von": "2027-01-01", "bis": "2027-06-30", "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 30}),
            aufruf("POST", "/api/abschnitt", {"von": "2027-07-01", "bis": "2027-09-30", "art": "teilzeit", "arbeitstage": "Mo,Di,Mi", "wochenstunden": 25}),
            aufruf("POST", "/api/abschnitt", {"von": "2027-10-01", "bis": "2028-12-31", "art": "teilzeit", "arbeitstage": "Mo,Do,Fr",
                                                "stunden_je_tag": {"Mo": "8:00", "Do": "6:01", "Fr": "5:00"}})]


def arbeitstag(z: random.Random, d: date) -> list:
    """Schritte eines Arbeitstags mit der Stempeluhr: ein bis zwei Einträge, Pause von Hand manchmal."""
    schritte, minute = [], z.choice((355, 420, 480, 495)) + z.randrange(20)
    for n in range(z.choice((1, 1, 2))):
        ort = z.choice(("ho", "ho", "dst"))
        dauer = z.randrange(150, 250) if n == 0 and z.random() < 0.4 else z.choice((300, 361, 480, 510, 540))
        if minute + dauer > LETZTE_MINUTE:
            break
        schritte += [zeit(d, minute), aufruf("POST", STEMPEL_URL, {"aktion": "start", "art": ort}), zeit(d, minute + dauer),
                     aufruf("POST", STEMPEL_URL, {"aktion": "stop", "als_pause": False, "pause": z.choice((None, None, None, 0, 20, 45)), "freigabe": False})]
        minute += dauer + z.choice((30, 70))
    return schritte


def monatsende_lesen(d: date) -> list:
    """Lese-Schritte am ersten Tag eines Monats (für den Vormonat), 07:00."""
    vor = d - timedelta(days=1)
    return [zeit(d, 420)] + [["l", p.format(j=vor.year, m=vor.month)] for p in LESEN_MONATSENDE]


def szenario(person: str) -> list:
    """Alle Schritte einer Person, deterministisch aus dem Samen: Tag für Tag, Urlaub, Krank, Dienstbefreiung, Zeitumstellung, Jahreswechsel mit laufender Uhr."""
    z = random.Random(SAMEN[person])
    s = [zeit(date(2027, 1, 1), 420)]
    if person == "b":
        s += teilzeit_abschnitte()
    s += [aufruf("PUT", "/api/urlaub", {"jahr": 2027, "uebertrag": 3.5, "konten": [{"herkunft": 2025, "tage": 5}]}), ["l", "/api/urlaub/2027"]]
    frei, d = set(), BEGINN
    while d <= ENDE:
        if d.day == 1 and d > BEGINN:
            s += monatsende_lesen(d)
        if d.weekday() < 5 and d not in frei:
            r = z.random()
            if r < 0.05:
                s += [zeit(d, 480), aufruf("PUT", TAG_URL, {"datum": d.isoformat(), "art": "urlaub"})]
            elif r < 0.07:
                bis = d + timedelta(days=1)
                s += [zeit(d, 480), aufruf("POST", KRANK_URL, {"von": d.isoformat(), "bis": bis.isoformat(), **({"attest": d.isoformat()} if z.random() < 0.5 else {})})]
                frei.add(bis)
            elif r < 0.09:
                s += [zeit(d, 480), aufruf("PUT", TAG_URL, {"datum": d.isoformat(), "art": DIENSTBEFREIUNG_TAG})]
            elif r < 0.11:
                s += [zeit(d, 480), aufruf("PUT", TAG_URL, {"datum": d.isoformat(), "art": "", "befreit": "2:00",
                                                           "eintraege": [{"art": "ho", "kommen": "08:00", "gehen": "13:00", "pause": ""}]})]
            elif d not in (date(2027, 12, 31),):
                s += arbeitstag(z, d)
        d += timedelta(days=1)
        if d == date(2027, 3, 28):                                # Zeitumstellung Frühjahr (Sonntag): Uhr von 01:30 bis 03:30 (2:00 bis 3:00 gibt es nicht)
            s += [zeit(d, 90), aufruf("POST", STEMPEL_URL, {"aktion": "start", "art": "ho"}), zeit(d, 210), aufruf("POST", STEMPEL_URL, {"aktion": "stop", "als_pause": False, "pause": None, "freigabe": False})]
        if d == date(2027, 10, 31):                               # Herbst: von 00:30 bis 05:00 über die doppelte Stunde
            s += [zeit(d, 30), aufruf("POST", STEMPEL_URL, {"aktion": "start", "art": "ho"}), zeit(d, 300), aufruf("POST", STEMPEL_URL, {"aktion": "stop", "als_pause": False, "pause": None, "freigabe": False})]
        if d == date(2027, 12, 31):                               # Jahreswechsel mit laufender Uhr
            s += [zeit(d, 1080), aufruf("POST", STEMPEL_URL, {"aktion": "start", "art": "dst"}), zeit(d, 1439), ["l", "/api/stempel"], ["l", "/api/jahr/2027"],
                  zeit(date(2028, 1, 1), 5), ["l", "/api/stempel"], ["l", "/api/jahr/2028"], ["l", "/api/urlaub/2028"], ["l", "/api/zutun"],
                  zeit(date(2028, 1, 2), 480), aufruf("POST", STEMPEL_URL, {"aktion": "stop", "ende": "19:30"}), ["l", "/api/stempel"]]
    s += [zeit(ENDE, 1000)] + [["l", p.format(j=j, m=m)] for j, m in ((2027, 12), (2028, 1)) for p in LESEN_MONATSENDE] + [["t", "/api/export.csv"]]
    return s


def normal(text):
    """Antwort als Objekt ohne die Kennung des Rückgängig (je Lauf zufällig), Sekunden der Uhr auf ganze Minuten (die Rechnerzeit läuft mit, unter Last sprang
    0 auf 1); Text bleibt Text."""
    try:
        o = json.loads(text)
    except ValueError:
        return text

    def ohne(x):
        """Entfernt den Schlüssel rueckgaengig überall und rundet sekunden auf Minuten ab."""
        if isinstance(x, dict):
            return {k: v // 60 if k == "sekunden" and isinstance(v, int) else ohne(v) for k, v in x.items() if k != "rueckgaengig"}
        return [ohne(v) for v in x] if isinstance(x, list) else x
    return ohne(o)


def unterschiede(a, b, pfad="") -> list:
    """Alle Stellen, an denen die Objekte a und b voneinander abweichen, als „Pfad: a | b“ (höchstens 12)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [u for k in sorted(set(a) | set(b)) for u in unterschiede(a.get(k), b.get(k), f"{pfad}/{k}")][:12]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [u for n, (x, y) in enumerate(zip(a, b)) for u in unterschiede(x, y, f"{pfad}[{n}]")][:12]
    return [] if a == b else [f"{pfad}: {str(a)[:80]} | {str(b)[:80]}"]


def lokal_abspielen(test, schritte: list) -> list:
    """Spielt die Schritte gegen den Dienst auf dem Rechner (Python, verstellte Wanduhr) ab; Rückgabe: [Status, Antwort] je Aufruf oder Lesen."""
    from tests import test_dbg8_2612_jahr as jahr
    from tests import test_gegen_jahreswechsel_debug as jw
    from tests.vorlage import SERVER_TAKT, server_starten
    from unittest import mock
    from daten import konfig, stempel
    if (time.timezone, time.altzone) != (-3600, -7200):
        test.skipTest("Der Rechner läuft nicht in Mitteleuropa: Die Ortszeit des Vergleichs wäre eine andere als die des Browsers")
    konfig.zuruecksetzen()
    test.addCleanup(konfig.zuruecksetzen)
    echt = stempel._ortszeit
    jahr.uhr_stellbar(test)
    ersatz = mock.patch.object(stempel, "_ortszeit", echt)      # die echten Zeitzonen-Daten wie im Browser (die Tabelle der Tests kennt die Lücke im Frühjahr anders)
    ersatz.start()
    test.addCleanup(ersatz.stop)
    jw.Wanduhr.wand = datetime(2027, 1, 1, 7, 0)
    server_starten(test, SERVER_TAKT)
    c = http.client.HTTPConnection("127.0.0.1", test.port, timeout=60)
    test.addCleanup(c.close)
    aus = []
    for art, *rest in schritte:
        if art == "u":
            jw.Wanduhr.wand = datetime.fromisoformat(rest[0])
            continue
        methode, pfad, daten = ("GET", rest[0], None) if art in "lt" else rest
        c.request(methode, pfad, body=None if daten is None else json.dumps(daten), headers=jahr.JSON_KOPF)
        r = c.getresponse()
        aus.append([r.status, normal(r.read().decode("utf-8-sig"))])
    return aus


JS_JAHR = r"""
const ZONE = "Europe/Berlin", HEAP_NACH = [100, 200, 300, 400];
const SZENARIEN = __SZENARIEN__;
const ZEITEN_SEITEN = __SEITEN__;
// Misst Start (Neuladen bis Übersicht), jede Seite (Adresse bis gezeichnet), Export und Sicherung (Antwortzeit) bei 375 px; Konsolenfehler seit dem Beginn.
async function bedienung() {
  const r = {seiten: {}}, m0 = meldungen.length;
  const t0 = Date.now(); await oeffnen(); r.start = await bis(() => js(UEBERSICHT), 60000) === null ? null : Date.now() - t0;
  for (const h of ZEITEN_SEITEN) { const t = Date.now(); const ok = await gehZu(h); r.seiten[h] = ok === null ? null : Date.now() - t; }
  for (const [name, pfad] of [["export", "api/export.csv"], ["sicherung", "api/sicherung"], ["jahr", "api/jahr/2027"]]) {
    const t = Date.now(); const a = await js(`fetch(${JSON.stringify(pfad)}).then(async r => ({status: r.status, n: (await r.arrayBuffer()).byteLength}))`);
    r[name] = {...a, ms: Date.now() - t};
  }
  r.meldungen = meldungen.slice(m0, m0 + 5);
  return r;
}
// Heap des Fensters und des Rechenkerns (JS) in Bytes nach erzwungener Speicherbereinigung, dazu Knoten und Listener des Fensters.
async function zaehlen() {
  const a = [...arbeiter].at(-1);
  for (const s of a ? [seite, a] : [seite]) { await cdp("HeapProfiler.collectGarbage", {}, s).catch(() => {}); }
  await warte(300);
  for (const s of a ? [seite, a] : [seite]) { await cdp("HeapProfiler.collectGarbage", {}, s).catch(() => {}); }
  const z = await cdp("Memory.getDOMCounters", {}, seite);
  const k = a ? await cdp("Runtime.getHeapUsage", {}, a).catch(() => ({})) : {};
  return {heap: (await cdp("Runtime.getHeapUsage", {}, seite)).usedSize, kern: k.usedSize ?? null, kernPuffer: k.backingStorageSize ?? null, knoten: z.nodes, listener: z.jsEventListeners};
}
// WASM-Speicher des Rechenkerns in Bytes, soweit der Arbeitsfaden ihn nennt.
async function kernSpeicher() {
  const a = [...arbeiter].at(-1);
  if (!a) return null;
  const t = await cdp("Runtime.evaluate", {expression: `(() => { try { return (self.pyodide?._module?.HEAPU8 || self.Module?.HEAPU8 || {}).length || null; } catch (e) { return null; } })()`, returnByValue: true}, a).catch(() => null);
  return t?.result?.value ?? null;
}
// Stellt die Uhr auf einen Zeitpunkt „JJJJ-MM-TTThh:mm“ in der Ortszeit.
const uhr = s => { const [d, z] = s.split("T"), [J, M, T] = d.split("-").map(Number), [h, mi] = z.split(":").map(Number); return uhrStellen(lokal(ZONE, J, M, T, h, mi)); };
// Spielt die Schritte über die Schnittstelle des Rechenkerns ab und sammelt die Antworten in r.antworten (Text); mitHeap: Heap nach HEAP_NACH Schritten.
async function abspielen(schritte, r, mitHeap) {
  let n = 0;
  for (const [art, a, b, c] of schritte) {
    if (art === "u") { await uhr(a); continue; }
    const t = (art === "a" ? await ant(a, b, c) : await ant("GET", a));
    r.antworten.push([t.status, typeof t.body === "string" ? t.body : JSON.stringify(t.body)]);
    if (mitHeap && art === "a" && HEAP_NACH.includes(++n)) r.heap.push({schritt: n, ...(await zaehlen()), wasm: await kernSpeicher()});
  }
}
async function jahrFall(person) {
  const schritte = SZENARIEN[person], r = {person, antworten: [], heap: [], schritte: schritte.length};
  await zoneSetzen(ZONE);
  await uhr(schritte[0][1]);
  await starten();
  await cdp("Emulation.setDeviceMetricsOverride", {width: 375, height: 812, deviceScaleFactor: 1, mobile: true}, seite);
  r.leer = await bedienung();
  await uhr(schritte[0][1]);
  const t0 = Date.now();
  await abspielen(schritte, r, true);
  r.abspielenMs = Date.now() - t0;
  await uhr("2028-01-31T17:00");
  r.voll = await bedienung();
  r.heapEnde = {...(await zaehlen()), wasm: await kernSpeicher()};
  return r;
}
// Alle Werte des Jahres, wie sie ein Gerät zeigt: Monate 2027 und Januar 2028, Jahre, Urlaub, Gleitzeit, Zu tun, Export. Rückgabe: [[Pfad, Status, Text]].
async function allesLesen() {
  const pfade = [...Array.from({length: 12}, (_, i) => `api/monat/2027/${i + 1}`), "api/monat/2028/1", "api/jahr/2027", "api/jahr/2028", "api/urlaub/2027", "api/urlaub/2028", "api/gleitzeit", "api/zutun", "api/export.csv"];
  const aus = [];
  for (const p of pfade) { const a = await ant("GET", p); aus.push([p, a.status, typeof a.body === "string" ? a.body : JSON.stringify(a.body)]); }
  return aus;
}
// Tab schläft: Zeitgeber der Seite ruhen und document.hidden ist wahr; beim Aufwachen geht die Uhr vor, die liegengebliebenen Zeitgeber laufen, visibilitychange und focus feuern.
const SCHLAF_SKRIPT = `(() => {
  const st = window.setTimeout.bind(window), si = window.setInterval.bind(window); window.__schlaf = false; window.__wartend = [];
  window.setTimeout = (f, ms, ...a) => st((...x) => window.__schlaf ? window.__wartend.push(() => f(...x)) : f(...x), ms, ...a);
  window.setInterval = (f, ms, ...a) => si((...x) => { if (!window.__schlaf) f(...x); }, ms, ...a);
  Object.defineProperty(document, "hidden", {get: () => window.__schlaf === true, configurable: true});
  Object.defineProperty(document, "visibilityState", {get: () => window.__schlaf ? "hidden" : "visible", configurable: true});
})()`;
const schlafen = () => js(`window.__schlaf = true; document.dispatchEvent(new Event("visibilitychange")); true`);
async function aufwachen(zeitpunkt) {
  await uhr(zeitpunkt);
  await js(`(() => { window.__schlaf = false; const w = window.__wartend; window.__wartend = []; document.dispatchEvent(new Event("visibilitychange")); window.dispatchEvent(new Event("focus")); w.forEach(f => f()); return true; })()`);
  await warte(2500);
}
const wechselStand = () => js(`({hash: location.hash, marker: window.__marker, jetzt: new Date().toString(),  heute: zeitHeuteIso(), titel: $("#titel")?.textContent || "", text: $("#inhalt").innerText.slice(0, 3000)})`);
async function wechselSchlafFall() {
  const r = {};
  await zoneSetzen(ZONE);
  await uhr("2027-12-31T18:00");
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: SCHLAF_SKRIPT}, seite);
  await starten();
  r.einrichten = [(await ant("PUT", "api/urlaub", {jahr: 2027, uebertrag: 3.5, konten: [{herkunft: 2025, tage: 5}, {herkunft: 2026, tage: 4}]})).status, (await ant("PUT", "api/tag", {datum: "2027-12-30", ho: "8:00", dst: "", art: "", notiz: ""})).status,
    (await ant("POST", "api/stempel", {aktion: "start", art: "dst"})).status];
  await uhr("2027-12-31T23:50");
  await js("window.__marker = 42; true");
  r.urlaub2027 = (await ant("GET", "api/urlaub/2027")).body;
  await gehZu("#/urlaub");
  r.vorher = await wechselStand();
  r.meldungenVorher = meldungen.length;
  for (const [name, zeitpunkt] of [["erster", "2028-01-01T09:00"], ["zweiter", "2028-01-02T08:00"]]) {
    await schlafen();
    await aufwachen(zeitpunkt);
    const w = {urlaub: await wechselStand(), api: {urlaub: (await ant("GET", "api/urlaub/2028")).body, zutun: ((await ant("GET", "api/zutun")).body.eintraege || []).map(e => e.id)}};
    await gehZu("#/start"); await warte(1500); w.start = await wechselStand();
    w.zahl = await js(`document.querySelector("#nav a[data-t=start] .zahl, #seitennav a[data-t=start] .zahl")?.textContent || ""`);
    await gehZu("#/jahr"); w.jahr = await wechselStand();
    await gehZu("#/urlaub");
    await js(`urlaubAnsicht("erweitert"); true`); await warte(800); w.erweitert = await wechselStand();
    await js(`urlaubAnsicht("einfach"); true`); await warte(300);
    r[name] = w;
  }
  r.meldungen = meldungen.slice(0, 5);
  return r;
}
// Das volle Jahr (Person a) auf Gerät A, über GitHub (Attrappe) auf Gerät B (leerer Speicher), die Sicherung von A auf Gerät C: überall dieselben Werte.
async function geraeteFall() {
  const r = {antworten: [], heap: []};
  github = "sim";
  await zoneSetzen(ZONE);
  await uhr(SZENARIEN.a[0][1]);
  await starten();
  await abspielen(SZENARIEN.a, r, false);
  await uhr("2028-01-31T17:00");
  r.einrichten = [(await anfrage("POST", "api/abgleich/passwort", {passwort: SYNC_PW})), (await anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN}}))];
  r.syncA = (await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW})).status;
  r.a = await allesLesen();
  r.sicherung = await js(`fetch("api/sicherung").then(r => r.arrayBuffer()).then(b => { let s = ""; const u = new Uint8Array(b); for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s); })`);
  r.dateien = [...sim.dateien.keys()].length;
  await cdp("Storage.clearDataForOrigin", {origin: ADRESSE.slice(0, -1), storageTypes: "indexeddb"}, seite);
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);
  r.leerB = (await ant("GET", "api/monat/2027/6")).body.tage.filter(t => t.ho && t.ho !== "00:00" || t.dst && t.dst !== "00:00").length;
  r.einrichtenB = [(await anfrage("POST", "api/abgleich/passwort", {passwort: SYNC_PW})), (await anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN}}))];
  r.syncB = (await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW})).status;
  r.b = await allesLesen();
  await cdp("Storage.clearDataForOrigin", {origin: ADRESSE.slice(0, -1), storageTypes: "indexeddb"}, seite);
  github = "aus";
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);
  r.wieder = (await js(`fetch("api/sicherung/wiederherstellen", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({bestaetigt: true, daten: ${JSON.stringify(r.sicherung)}})}).then(async r => ({status: r.status}))`)).status;
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);
  r.c = await allesLesen();
  delete r.sicherung; delete r.antworten;
  r.meldungen = meldungen.slice(0, 5);
  return r;
}
const FAELLE8J = `  jahr_a: () => jahrFall("a"),
  jahr_b: () => jahrFall("b"),
  wechsel: () => wechselSchlafFall(),
  geraete: () => geraeteFall(),
`
"""


def _treiber() -> str:
    """Der Treiber aus Durchgang 7 mit den Fällen dieser Datei (die Szenarien stehen als Daten darin)."""
    t = _treiber_dbg7()
    js = JS_JAHR.replace("__SZENARIEN__", json.dumps({p: szenario(p) for p in SAMEN})).replace("__SEITEN__", json.dumps(list(SEITEN)))
    faelle = js.rsplit("const FAELLE8J = `", 1)
    return t.replace("const FAELLE = {", faelle[0] + "const FAELLE = {", 1).replace(ANFANG_ALT, faelle[1].rsplit("`", 1)[0] + ANFANG_ALT, 1)


@unittest.skipIf(GRUND, GRUND)
class WebAppEinJahr(unittest.TestCase):
    """Zwei Personen ein Jahr lang in Chrome (Pyodide) gegen denselben Ablauf im Dienst auf dem Rechner."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App und spielt beide Personen gleichzeitig in Chrome ab."""
        ordner = tempfile.mkdtemp(prefix="pruef-dbg8j-")
        try:
            web, web_b = _bauen_zwei(ordner)
            treiber = os.path.join(ordner, "treiber.mjs")
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(_treiber())
            faelle = ("jahr_a", "jahr_b", "wechsel", "geraete")
            with concurrent.futures.ThreadPoolExecutor(len(faelle)) as pool:
                cls.chrome = dict(zip(faelle, pool.map(lambda fall: _lauf_zwei(treiber, web, web_b, fall), faelle)))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)

    def _vergleichen(self, person: str) -> None:
        """Jede Antwort im Browser gleicht der des Dienstes auf dem Rechner (Status und Inhalt)."""
        e = self.chrome[f"jahr_{person}"]
        self.assertNotIn("fehler", e, e)
        lokal = lokal_abspielen(self, szenario(person))
        browser = [[s, normal(t)] for s, t in e["antworten"]]
        self.assertEqual(len(browser), len(lokal))
        abweichungen = [(n, a, b) for n, (a, b) in enumerate(zip(browser, lokal)) if a != b]
        self.assertEqual([], [(n, unterschiede(a, b)) for n, a, b in abweichungen[:5]], f"{len(abweichungen)} Abweichungen von {len(lokal)}")
        unerwartet = [(n, s, str(t)[:100]) for n, (s, t) in enumerate(browser) if s != 200 and not (s == 400 and ABGEWIESEN_OK in str(t))]
        self.assertEqual([], unerwartet, "jede Ablehnung ausser den Stunden an freien Tagen ist ein Fehler im Ablauf")
        print(f"MESSUNG {person}: {len(lokal)} Antworten gleich, abgespielt in {e['abspielenMs']} ms; 400er: {sum(s == 400 for s, _ in browser)}", file=sys.stderr)

    def _bedienung(self, person: str) -> None:
        """Bedienung bei 375 px mit vollem Jahr: Seiten gezeichnet, Zeiten in Grenzen, keine Konsolenfehler; Heap des Rechenkerns wächst nicht stetig."""
        e = self.chrome[f"jahr_{person}"]
        print("MESSUNG Bedienung", person, json.dumps({k: e[k] for k in ("leer", "voll", "heap", "heapEnde")}), file=sys.stderr)
        for stand in ("leer", "voll"):
            b = e[stand]
            self.assertEqual(b["meldungen"], [], b)
            self.assertIsNotNone(b["start"], b)
            self.assertLess(b["start"], START_MAX_MS, b)
            self.assertTrue(all(ms is not None and ms < SEITE_MAX_MS for ms in b["seiten"].values()), b["seiten"])
            for name in ("export", "sicherung", "jahr"):
                self.assertEqual(b[name]["status"], 200, b)
                self.assertLess(b[name]["ms"], DOWNLOAD_MAX_MS, b)
        heap = [h["heap"] for h in e["heap"]]
        self.assertEqual(len(heap), len(HEAP_NACH), e["heap"])
        self.assertLess(heap[-1] - heap[1], HEAP_WACHSTUM_MAX, e["heap"])
        puffer = [h["kernPuffer"] for h in e["heap"]]                 # Puffer des Arbeitsfadens (ArrayBuffer, darin der WASM-Speicher, soweit Chrome ihn mitzählt)
        self.assertTrue(all(puffer), e["heap"])
        self.assertLess(puffer[-1] - puffer[1], HEAP_WACHSTUM_MAX, e["heap"])

    def test_vollzeit_ein_jahr_gleicht_dem_dienst_auf_dem_rechner(self):
        self._vergleichen("a")

    def test_teilzeit_mit_wechsel_gleicht_dem_dienst_auf_dem_rechner(self):
        self._vergleichen("b")

    def test_bedienung_mit_vollem_jahr_bei_375_px(self):
        self._bedienung("a")

    def test_wechsel_ins_neue_jahr_bei_offener_seite_nach_dem_schlaf(self):
        e = self.chrome["wechsel"]
        self.assertNotIn("fehler", e, e)
        self.assertEqual(e["einrichten"], [200, 200, 200], e)
        self.assertIn("Erholungsurlaub 2027", e["vorher"]["text"])
        for name, tag in (("erster", "2028-01-01"), ("zweiter", "2028-01-02")):
            with self.subTest(aufgewacht=tag):
                w = e[name]
                for seite in ("urlaub", "start", "jahr", "erweitert"):
                    self.assertEqual((w[seite]["heute"], w[seite]["marker"]), (tag, 42), f"{seite}: Tag nachgezogen, Seite nicht neu geladen")
                self.assertIn("Erholungsurlaub 2028", w["urlaub"]["text"])
                self.assertIn("Jahr 2028", w["jahr"]["text"])
                self.assertIn("stempel-offen", w["api"]["zutun"], "laufende Uhr über den Jahreswechsel steht unter Zu tun")
                self.assertEqual(w["zahl"], "1", "Zahl am Symbol")
                self.assertEqual([k["herkunft"] for k in w["api"]["urlaub"]["konten"]], [2025, 2026])
                self.assertEqual(w["api"]["urlaub"]["rest"], 60, "30 Tage 2028 plus 30 Tage Resturlaub aus 2027")
                for teil in ("Erholungsurlaub 2028", "Resturlaub 2027 bis 31.03.", "aus 2025: 5 Tage", "aus 2026: 4 Tage", "Verlauf 2028"):
                    self.assertIn(teil, w["erweitert"]["text"].replace("\u00a0", " "))
        self.assertEqual(e["meldungen"], [], e)

    def test_volles_jahr_auf_zwei_geraeten_und_nach_der_sicherung_gleich(self):
        e = self.chrome["geraete"]
        self.assertNotIn("fehler", e, e)
        self.assertEqual((e["einrichten"], e["syncA"], e["dateien"], e["leerB"], e["einrichtenB"], e["syncB"], e["wieder"]), ([200, 200], 200, 1, 0, [200, 200], 200, 200), e)
        a = [(p, s, normal(t)) for p, s, t in e["a"]]
        self.assertTrue(all(s == 200 for _, s, _ in a))
        for name in ("b", "c"):
            with self.subTest(geraet=name):
                gleich = [(p, s, normal(t)) for p, s, t in e[name]]
                self.assertEqual([], [(p, unterschiede(x, y)) for (p, _, x), (_, _, y) in zip(a, gleich) if x != y])
                self.assertEqual(len(a), len(gleich))


if __name__ == "__main__":
    unittest.main()
