# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 7, Web-App ohne Server, in echtem Chrome (Fehlersuche 26.12.2026, nur erfundene Daten, nur lokale Attrappen).

(haengt_auto) GitHub antwortet nie, die AUTOMATISCHE Synchronisierung wartet höchstens auf die Vorprüfung von kern.js (Frist 8 s, höchstens AUTO_MAX_S; seit 27.12.2026 hält sie den Rechenkern nicht mehr an, Tippen bleibt schnell), ein zweiter Versuch gleich danach
  fragt nur die Vorprüfung noch einmal, Python geht nicht erneut ins Netz (Abstand nach Fehlversuch); danach klappt die Synchronisierung von Hand, nichts doppelt, nichts verloren.
(neuladen) Seite wird mitten im hängenden Synchronisieren neu geladen: Daten vollständig, nächste Synchronisierung ohne Doppelung.
(manip) Manipulierte Eingaben (Profil, Datei eines anderen Geräts, Wiederherstellen, Tag mit HTML): Status unter 500, keine internen Details, eigene Daten unverändert, nichts ausgeführt.
(speicher_weg) Zwischenspeicher teilweise gelöscht (ohne Netz) und Browserdaten bei offener Seite gelöscht: sichtbare Meldung statt leerer Seite.
(geheim) Erfundenes Token und Passwort erscheinen nie in Konsole, Adresse, Seitentext, Speicher der Seite oder Antworten (Konfiguration, Synchronisierung, Sicherung).
Bau, Dateiserver, Chrome-Steuerung und GitHub-Attrappe kommen aus test_gegen_starthaenger.py und test_gegen_dbg5_2612_webapp.py."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg5_2612_webapp import _bauen_zwei, _lauf_zwei, _treiber as _treiber_dbg5  # noqa: E402
from test_gegen_starthaenger import GRUND  # noqa: E402

AUTO_MAX_S = 12                                      # so lange braucht ein automatisches Synchronisieren höchstens, wenn GitHub nie antwortet: Vorprüfung 8 s (GITHUB_FRIST_MS in kern.js) plus Reserve; vorher Frist 15 s plus Reserve (synchrones XHR)
TIPPEN_MAX_MS = 1000                                 # Speichern während der Vorprüfung (vorher rund 14 s)
HAND_MAX_S = 25                                      # von Hand: Frist 15 s plus Rechenreserve
ANFANG_ALT = "  tabs: () => tabsFall(),"
FAELLE = ("haengt_auto", "neuladen", "manip", "speicher_weg", "geheim")
INTERN = ("Traceback", "File \"", ".py", "sqlite", "OverflowError", "KeyError", "TypeError", "AttributeError", "pyodide", "line ")

JS7 = r"""
// Rohe Anfrage aus der Seite; koerper ist ein JS-Ausdruck (Text), damit auch riesige Werte ohne Umweg gebaut werden.
const roh = (methode, pfad, koerper) => js(`(async () => { const k = ${koerper}; const r = await fetch(${JSON.stringify(pfad)}, {method: ${JSON.stringify(methode)}, headers: {"Content-Type": "application/json"}, body: JSON.stringify(k)}); return {status: r.status, text: (await r.text()).slice(0, 1500)}; })()`);
const rohGet = pfad => js(`fetch(${JSON.stringify(pfad)}).then(async r => ({status: r.status, text: (await r.text()).slice(0, 200000)}))`);
const tagPut7 = (datum, notiz = "") => ant("PUT", "api/tag", {datum, ho: "8:00", dst: "", art: "", notiz});
const tage7 = () => js(`fetch("api/monat/2027/2").then(r => r.json()).then(m => m.tage.filter(t => t.ho && t.ho !== "00:00").map(t => t.datum + ":" + t.ho))`);
const syncEinrichten7 = async () => {
  github = "sim";
  await starten();
  await anfrage("POST", "api/abgleich/passwort", {passwort: SYNC_PW});
  await anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN}});
  await syncStufe("ok", [], "2027-03-01");
};
async function haengtAutoFall() {
  await syncEinrichten7();
  for (const d of ["2027-02-01", "2027-02-02"]) await tagPut7(d);
  await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});                       // schließt das Rückgängig-Fenster (sonst wartet die Automatik darauf und geht nie ins Netz)
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);                            // neuer Arbeitsfaden: die gelungene Vorprüfung von eben gilt nicht mehr
  sim.fehler = [{wenn: m => m !== "OPTIONS", art: "halten", rest: -1}]; sim.halten = [];   // GitHub antwortet auf nichts
  const t0 = Date.now();
  const auto1 = ant("POST", "api/abgleich/jetzt", {automatik: true}).then(a => ({status: a.status, ms: Date.now() - t0, text: a.body?.fehler || ""}));
  await warte(1000);
  const t1 = Date.now(), tippen = await tagPut7("2027-02-03"), tippenMs = Date.now() - t1;
  const erster = await auto1, gehalten1 = sim.halten.length;
  const t2 = Date.now(), zweiter = await ant("POST", "api/abgleich/jetzt", {automatik: true}), zweiterMs = Date.now() - t2;
  const gehalten2 = sim.halten.length;
  sim.fehler = [];
  const t3 = Date.now(), hand = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}), handMs = Date.now() - t3;
  return {erster, tippen, tippenMs, gehalten1, zweiter: {status: zweiter.status, ms: zweiterMs}, gehalten2, hand: {status: hand.status, ms: handMs},
    dateien: [...sim.dateien.keys()].length, tage: await tage7(), meldungen: meldungen.slice(0, 5)};
}
async function neuladenFall() {
  await syncEinrichten7();
  for (const d of ["2027-02-01", "2027-02-02"]) await tagPut7(d);
  sim.fehler = [{wenn: gleich("GET", "/contents/"), art: "halten", rest: -1}]; sim.halten = [];
  ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}).catch(() => null);
  await warte(1500);
  await oeffnen();
  const da = await bis(() => js(UEBERSICHT), 60000);
  const nachNeuladen = da === null ? null : await tage7();
  sim.fehler = [];
  const hand = da === null ? null : await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  const nochmal = da === null ? null : await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  return {da: da !== null, nachNeuladen, hand: hand && hand.status, nochmal: nochmal && nochmal.status, dateien: [...sim.dateien.keys()].length,
    tage: da === null ? null : await tage7(), meldungen: meldungen.slice(0, 5)};
}
const GROSS = "'x'.repeat(9 * 1024 * 1024)";
const HTML = '"<img src=x onerror=window.__pwn=1><script>window.__pwn=2</script>"';
const MANIP = [
  ["profil-liste", "POST", "api/profile/import", "[]"], ["profil-text", "POST", "api/profile/import", '"x"'], ["profil-null", "POST", "api/profile/import", "null"],
  ["profil-typen", "POST", "api/profile/import", '({name: [1, 2], werte: "x", wochenstunden: {a: 1}})'],
  ["profil-riesig", "POST", "api/profile/import", '({name: "p", wochenstunden: 1e308, urlaub_tage: 10 ** 40, arbeitstage: -1})'],
  ["profil-html", "POST", "api/profile/import", `({name: ${HTML}, notiz: ${HTML}})`], ["profil-lang", "POST", "api/profile/import", "({name: 'n'.repeat(1000000)})"],
  ["profil-gross", "POST", "api/profile/import", `({name: ${GROSS}})`],
  ["datei-typen", "POST", "api/abgleich/einlesen", '({name: 5, daten: [], passwort: {}})'], ["datei-html", "POST", "api/abgleich/einlesen", `({name: "abgleich-aaaaaaaaaaaaaaaaaaaaaaaa.zsich", daten: btoa("<html><script>window.__pwn=3</script>"), passwort: "x"})`],
  ["datei-leer", "POST", "api/abgleich/einlesen", '({name: "abgleich-aaaaaaaaaaaaaaaaaaaaaaaa.zsich", daten: "", passwort: "x"})'],
  ["datei-gross", "POST", "api/abgleich/einlesen", `({name: "abgleich-aaaaaaaaaaaaaaaaaaaaaaaa.zsich", daten: ${GROSS}, passwort: "x"})`],
  ["datei-name-html", "POST", "api/abgleich/einlesen", `({name: ${HTML}, daten: "AAAA", passwort: ""})`],
  ["koppel-typen", "POST", "api/abgleich/koppeln/annehmen", '({code: {a: 1}})'], ["koppel-html", "POST", "api/abgleich/koppeln/annehmen", `({code: ${HTML}})`], ["koppel-lang", "POST", "api/abgleich/koppeln/annehmen", "({code: 'k'.repeat(5000000)})"],
  ["sich-typen", "POST", "api/sicherung/wiederherstellen", '({daten: 5, bestaetigt: true})'], ["sich-liste", "POST", "api/sicherung/wiederherstellen", '({daten: ["a"], bestaetigt: true})'],
  ["sich-gross", "POST", "api/sicherung/wiederherstellen", `({daten: ${GROSS}, bestaetigt: true})`],
  ["zsich-typen", "POST", "api/handysicherung/wiederherstellen", '({daten: {}, passwort: 10 ** 30, bestaetigt: true})'],
  ["zsich-html", "POST", "api/handysicherung/wiederherstellen", `({daten: btoa("<script>window.__pwn=4</script>"), passwort: ${HTML}, bestaetigt: true})`],
  ["tag-riesig", "PUT", "api/tag", '({datum: "2027-02-10", ho: "99999999999999999999:00", dst: "", art: "", notiz: ""})'],
  ["tag-jahr", "PUT", "api/tag", '({datum: "99999-02-10", ho: "8:00", dst: "", art: "", notiz: ""})'],
  ["tag-notiz-lang", "PUT", "api/tag", "({datum: '2027-02-10', ho: '8:00', dst: '', art: '', notiz: 'n'.repeat(3000000)})"],
  ["tag-typen", "PUT", "api/tag", '({datum: [1], ho: {}, dst: 5, art: null, notiz: []})'],
];
async function manipFall() {
  await starten();
  await tagPut7("2027-02-01");
  const vorher = {tage: await tage7(), konfig: JSON.stringify(await rohGet("api/konfig"))};
  const ergebnisse = [];
  let davor = vorher.tage;
  for (const [name, methode, pfad, koerper] of MANIP) {
    let r; try { r = await roh(methode, pfad, koerper); } catch (e) { r = {status: -1, text: "Ausnahme: " + e.message}; }
    const tage = await tage7();
    ergebnisse.push({name, status: r.status, text: r.text.slice(0, 400), tage, davor}); davor = tage;
  }
  // Erfundener Text mit HTML in einer Notiz: gespeichert, aber nur als Text angezeigt.
  const notiz = await tagPut7("2027-02-04", "<img src=x onerror=window.__pwn=5>");
  await js(`tagBearbeiten("2027-02-04"); 1`); await warte(600);
  const blatt = await js(`({feld: document.querySelector("#e-notiz")?.value, bild: !!document.querySelector("#blatt img[src=x]")})`);
  await js("blattZuOhneFrage(); 1");
  for (const hash of ["#/monat", "#/regeln", "#/sync", "#/suche"]) await gehZu(hash);
  const nachher = {tage: await tage7(), konfig: JSON.stringify(await rohGet("api/konfig"))};
  return {ergebnisse, vorher, nachher, notiz: notiz.status, blatt, pwn: await js("window.__pwn === undefined ? null : window.__pwn"), bildImSeitenbaum: await js(`!!document.querySelector("img[src=x]")`),
    lebt: await js(UEBERSICHT), meldungen: meldungen.slice(0, 5)};
}
async function speicherWegFall() {
  await starten();
  if (await bis(() => js(`!!navigator.serviceWorker.controller`), 60000) === null) throw new Error("kein Dienst-Skript");
  await tagPut7("2027-02-01");
  // (a) Zwischenspeicher teilweise gelöscht (Skripte weg, Startseite noch da: ohne die Prüfung in sw.js bliebe ein leeres Gerüst), Netz weg, Seite neu laden.
  const geloescht = await js(`caches.keys().then(async ks => { let n = 0; for (const k of ks) { const c = await caches.open(k); const reqs = await c.keys(); for (const r of reqs.filter((r, i) => !r.url.includes("index.html") && (r.url.includes("grundlage.js") || i % 2 === 0))) { await c.delete(r); n++; } } return n; })`);
  SERVER_AUS.an = true;
  await oeffnen().catch(() => null);
  await bis(() => js(`/Internet verbinden/.test(document.body.innerText)`), 30000);   // unter Last steht so lange noch die alte Seite da
  const teil = await js(`({alt: !!window.__alt, text: (document.body.innerText || "").trim().slice(0, 300), kinder: document.body.children.length, start: document.getElementById("start-text")?.textContent || ""})`);
  SERVER_AUS.an = false;
  await oeffnen().catch(() => null);
  const wieder = await bis(() => js(UEBERSICHT), 60000);
  // (b) Alle Browserdaten der Herkunft bei offener Seite gelöscht (IndexedDB, Caches, Dienst-Skript).
  // Wie „Websitedaten löschen“ in den Browsereinstellungen, aus der Seite (der Rechenkern hält die Datenbank offen).
  const loeschen = await js(`(async () => { for (const k of await caches.keys()) await caches.delete(k); localStorage.clear(); for (const d of await indexedDB.databases()) indexedDB.deleteDatabase(d.name); return "ok"; })()`);
  await warte(1500);
  const nachLoeschen = await Promise.race([tagPut7("2027-02-02").then(a => ({status: a.status, fehler: a.body?.fehler || ""})), warte(30000).then(() => ({status: "zeit"}))]);
  const seite = await js(`({text: (document.body.innerText || "").trim().slice(0, 300), blattOffen: typeof blattOffen === "function" ? blattOffen() : null})`);
  return {geloescht, loeschen, teil, wiederGestartet: wieder !== null, nachLoeschen, seite, meldungen: meldungen.slice(0, 5)};
}
async function geheimFall() {
  await syncEinrichten7();
  const hrefVorher = await js("location.href");
  sim.fehler = [{wenn: gleich("PUT", "/contents/abgleich-"), art: "status", code: 401, rest: 1}];
  const fehl = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  sim.fehler = [];
  await gehZu("#/sync"); await warte(800);
  const funde = {};
  for (const p of ["api/konfig", "api/abgleich", "api/abgleich/datei", "api/sicherung", "api/handysicherung", "api/export/csv/2027/3", "api/export/json", "api/profile", "api/papierkorb"]) {
    const r = await rohGet(p); funde[p] = {status: r.status, token: r.text.includes(TOKEN), passwort: r.text.includes(SYNC_PW), laenge: r.text.length};
  }
  const seitentext = await js(`document.body.innerText`);
  const speicher = await js(`JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)])`);
  return {fehl: JSON.stringify(fehl).slice(0, 600), funde, href: await js("location.href"), hrefVorher, seitenToken: seitentext.includes(TOKEN), seitenPasswort: seitentext.includes(SYNC_PW),
    speicherToken: speicher.includes(TOKEN), speicherPasswort: speicher.includes(SYNC_PW), konsole: JSON.stringify(meldungen), tokenInKonsole: JSON.stringify(meldungen).includes(TOKEN),
    passwortInKonsole: JSON.stringify(meldungen).includes(SYNC_PW), tokenImFehler: JSON.stringify(fehl).includes(TOKEN), meldungen: meldungen.slice(0, 5)};
}
const FAELLE7 = `  haengt_auto: () => haengtAutoFall(),
  neuladen: () => neuladenFall(),
  manip: () => manipFall(),
  speicher_weg: () => speicherWegFall(),
  geheim: () => geheimFall(),
`
"""


def _treiber() -> str:
    """Der Treiber aus Durchgang 5 (Attrappe, Fassungen, Fälle) mit den Fällen dieser Datei."""
    t = _treiber_dbg5()
    if ANFANG_ALT not in t:
        raise AssertionError("Treiber umgebaut: Fall-Liste fehlt")
    faelle = JS7.rsplit("const FAELLE7 = `", 1)
    return t.replace("const FAELLE = {", faelle[0] + "const FAELLE = {", 1).replace(ANFANG_ALT, faelle[1].rsplit("`", 1)[0] + ANFANG_ALT, 1)


def _lauf(fall: str) -> dict:
    """Baut die Web-App (zweimal, wie Durchgang 5) und spielt genau einen Fall im eigenen Treiber durch."""
    ordner = tempfile.mkdtemp(prefix="pruef-dbg7-")
    try:
        web, web_b = _bauen_zwei(ordner)
        treiber = os.path.join(ordner, "treiber.mjs")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(_treiber())
        return _lauf_zwei(treiber, web, web_b, fall)
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


@unittest.skipIf(GRUND, GRUND)
class WebAppDurchgang7(unittest.TestCase):
    """Störungen und Sicherheit der Web-App ohne Server in Chrome (jeder Fall baut und startet einmal; die Fälle laufen nacheinander)."""

    def _fall(self, name: str) -> dict:
        """Ergebnis des Falls; rot, wenn der Treiber selbst scheiterte."""
        e = _lauf(name)
        self.assertNotIn("fehler", e, e)
        return e

    def test_automatische_synchronisierung_wartet_hoechstens_auf_die_vorpruefung(self):
        e = self._fall("haengt_auto")
        self.assertLess(e["erster"]["ms"], AUTO_MAX_S * 1000, f"Automatische Synchronisierung hielt den Rechenkern {e['erster']['ms']} ms auf: {e}")
        self.assertLess(e["tippenMs"], TIPPEN_MAX_MS, "Tippen wartet nicht auf die Vorprüfung")
        self.assertEqual(e["tippen"].get("status"), 200, e)
        self.assertLess(e["zweiter"]["ms"], AUTO_MAX_S * 1000, f"Zweiter automatischer Versuch gleich nach dem Fehlschlag wartet nur auf die Vorprüfung: {e}")
        self.assertLessEqual(e["gehalten2"], e["gehalten1"] + 1, "höchstens die eine Vorprüfung mehr, Python geht im Abstand nach dem Fehlversuch nicht ins Netz")
        self.assertEqual(e["hand"]["status"], 200, e)
        self.assertLess(e["hand"]["ms"], HAND_MAX_S * 1000, e)
        self.assertEqual(e["dateien"], 1, "nichts doppelt")
        self.assertEqual(sorted(e["tage"]), ["2027-02-01:08:00", "2027-02-02:08:00", "2027-02-03:08:00"], "nichts verloren")

    def test_neuladen_mitten_im_synchronisieren_verliert_nichts_und_doppelt_nichts(self):
        e = self._fall("neuladen")
        self.assertTrue(e["da"], e)
        self.assertEqual(sorted(e["nachNeuladen"]), ["2027-02-01:08:00", "2027-02-02:08:00"], e)
        self.assertEqual((e["hand"], e["nochmal"]), (200, 200), e)
        self.assertEqual(e["dateien"], 1, "nichts doppelt")
        self.assertEqual(sorted(e["tage"]), ["2027-02-01:08:00", "2027-02-02:08:00"], e)

    def test_manipulierte_eingaben_aendern_nichts_und_verraten_nichts(self):
        e = self._fall("manip")
        for r in e["ergebnisse"]:
            with self.subTest(fall=r["name"]):
                self.assertTrue(0 < r["status"] < 500, r)
                for wort in INTERN:
                    self.assertNotIn(wort, r["text"], r)
                if r["status"] >= 400:
                    self.assertEqual(r["tage"], r["davor"], f"abgelehnte Eingabe ändert keine Tage: {r}")
        self.assertEqual(e["nachher"]["konfig"], e["vorher"]["konfig"], "Konfiguration unverändert")
        self.assertIsNone(e["pwn"], "nichts wurde ausgeführt")
        self.assertFalse(e["bildImSeitenbaum"] or e["blatt"]["bild"], "HTML in Texten wird nur als Text gezeigt")
        self.assertEqual(e["blatt"]["feld"], "<img src=x onerror=window.__pwn=5>", "Notiz kommt unverändert als Text zurück")
        self.assertTrue(e["lebt"], "die App läuft danach weiter")
        self.assertEqual(e["meldungen"], [], e["meldungen"])

    def test_zwischenspeicher_weg_zeigt_meldung_statt_leerer_seite(self):
        e = self._fall("speicher_weg")
        self.assertNotIn("ERR_", e["teil"]["text"], f"Teilweise gelöschter Zwischenspeicher ohne Netz: Fehlerseite des Browsers statt Meldung der App: {e['teil']}")
        self.assertIn("Bitte mit Internet verbinden", e["teil"]["text"], e["teil"])   # Wortlaut der Hinweisseite aus sw.js
        self.assertTrue(e["wiederGestartet"], "mit Netz startet die App wieder")
        self.assertEqual(e["loeschen"], "ok", e)
        self.assertNotEqual(e["nachLoeschen"]["status"], "zeit", e)
        self.assertTrue(e["seite"]["text"], f"Nach gelöschten Browserdaten bei offener Seite ist die Seite nicht leer: {e}")

    def test_token_und_passwort_tauchen_nirgends_auf(self):
        e = self._fall("geheim")
        self.assertEqual(e["href"].split("#")[0], e["hrefVorher"].split("#")[0], "Adresse bleibt ohne Geheimnis")
        for ort in ("seitenToken", "seitenPasswort", "speicherToken", "speicherPasswort", "tokenInKonsole", "passwortInKonsole", "tokenImFehler"):
            self.assertFalse(e[ort], f"{ort}: {e}")
        for pfad, f in e["funde"].items():
            self.assertFalse(f["token"] or f["passwort"], f"{pfad}: {f}")
        self.assertEqual(e["funde"]["api/konfig"]["status"], 200, e["funde"])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(_lauf(sys.argv[1]), indent=1, ensure_ascii=False))
    else:
        unittest.main()
