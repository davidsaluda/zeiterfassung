# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 5, Web-App und gemeinsame Oberfläche (Fehlersuche 26.12.2026), unabhängig vom Bauteam geschrieben (nur Tests, erfundene Daten).

Alles läuft in Node mit Attrappen aus dem echten Quelltext (kein Chrome, kein Pyodide nötig):
(a) Blatt „Wiederherstellen“: Die Fehlermeldung zur alten Datei verschwindet, sobald eine andere Datei gewählt wird.
(b) QR-Code lesen beim Koppeln: Ein Code ohne 16 Zeichen endet nicht still nach 60 s.
(c) Stempeluhr mit Beginn an einem künftigen Tag: Hinweis, „Beginn korrigieren“, danach normales Gehen.
(2) Speicher voll: Die Antwort des Rechenkerns (507) kommt als verständliche Meldung an, nie als stiller Erfolg.
(3) Zwei Fenster: Die Sperre „zeiterfassung-daten“ liegt vor dem Rechenkern und lässt ein zweites Fenster nie weiterlaufen.
(4) Neue Version (mobil/web/sw.js): abgebrochener Download, falsche Summe, verfälschter alter Zwischenspeicher, Aufräumen alter Lager.
(5) api(): Status 401, 403, 404, 409, 429, 5xx, Netz weg, abgeschnittene Antwort.

Rot, solange die Behebung fehlt (Stand der Messung 26.12.2026, vor einer Behebung):
- WiederherstellenMeldung: dateiNameZeigen (sicherung.js) lässt die alte Meldung in #wh-fehler stehen.
- QrCodeLesen: syncScannen (sync.js) liest einen fremden Code, ignoriert ihn und endet erst nach 60 s ohne Meldung.
- ApiAntwort.test_abgeschnittene_antwort_ist_kein_erfolg: api() (grundlage.js) macht aus einer unlesbaren Antwort mit Status 200 ein leeres Ergebnis."""
import json
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, ".."))
from webtext import block, lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, laeuft, node  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

MOBIL_WEB = os.path.join(HIER, "..", "mobil", "web")


def _zeilen(js: str, *anfaenge: str) -> str:
    """Einzeilige Festlegungen aus js, die mit einem der anfaenge beginnen (ein Satz Zeilen, durch Zeilenumbruch getrennt)."""
    return "\n".join(z for z in js.splitlines() if z.startswith(anfaenge))


def _mobil(name: str) -> str:
    """Text einer Datei aus mobil/web (UTF-8)."""
    with open(os.path.join(MOBIL_WEB, name), encoding="utf-8") as f:
        return f.read()


@MIT_NODE
class WiederherstellenMeldung(unittest.TestCase):
    """Blatt „Wiederherstellen“ (sicherung.js): Meldungen zur alten Datei gelten nicht für die neue."""

    def _gewaehlt(self, datei: dict) -> dict:
        """Ruft dateiNameZeigen mit der gewählten Datei auf, nachdem eine Prüfung „keine Datenbank-Sicherung“ gemeldet hat."""
        s = lesen("seiten/sicherung.js")
        prog = "\n".join([
            "const el = {'#wh-name': {textContent: ''}, '#wh-fehler': {innerHTML: '<div class=\"fehler\">Die Datei ist keine Datenbank-Sicherung dieser App (.db)</div>'},"
            " '#wh-datei': {accept: '.db'}};",
            "const $ = s => el[s]; const document = {querySelectorAll: () => []};",
            _zeilen(s, "const DATUM_BINDESTRICH", "const WH_ARTEN_DB", "const istZsich"),
            block(s, "function dateiNameZeigen("),
            f"dateiNameZeigen('', {{files: [{json.dumps(datei)}]}});",
            "console.log(JSON.stringify({fehler: el['#wh-fehler'].innerHTML, name: el['#wh-name'].textContent}));"])
        return node_json(prog)

    def test_neue_datei_nimmt_die_alte_meldung_weg(self):
        """Ablauf: falsche Datei gewählt, Meldung steht, dann die richtige Datei wählen: Die Meldung darf nicht stehen bleiben."""
        aus = self._gewaehlt({"name": "zeiterfassung-2026-12-01.db"})
        self.assertEqual(aus["name"], "zeiterfassung-2026\u201112\u201101.db")
        self.assertEqual(aus["fehler"], "")

    def test_ohne_datei_ebenfalls_leer(self):
        """Abbrechen der Dateiwahl (keine Datei) räumt die Meldung ebenso weg."""
        s = lesen("seiten/sicherung.js")
        prog = "\n".join([
            "const el = {'#wh-name': {textContent: ''}, '#wh-fehler': {innerHTML: 'alt'}, '#wh-datei': {accept: '.db'}};",
            "const $ = s => el[s]; const document = {querySelectorAll: () => []};",
            _zeilen(s, "const DATUM_BINDESTRICH", "const WH_ARTEN_DB", "const istZsich"),
            block(s, "function dateiNameZeigen("),
            "dateiNameZeigen('', {files: []});",
            "console.log(JSON.stringify({fehler: el['#wh-fehler'].innerHTML}));"])
        self.assertEqual(node_json(prog)["fehler"], "")

    def test_andere_dateiwahlen_lassen_keine_alte_meldung_stehen(self):
        """Import (Profil) und Sync-Datei zeichnen ihr Meldungsfeld bei der nächsten Wahl neu: Profil über zeigen(), Sync mit „wird eingelesen“."""
        profil = block(lesen("seiten/einstellungen_module.js"), "async function profilSenden(")
        self.assertIn("zeigen()", profil)
        self.assertIn("Datei wird eingelesen", block(lesen("seiten/sync.js"), "async function syncEinlesen("))


@MIT_NODE
class QrCodeLesen(unittest.TestCase):
    """syncScannen (sync.js) mit einer Attrappe der Android-Hülle: erfundene Codes, erfundene Uhr."""

    def _lauf(self, code: str, kopplung_ok: bool = True) -> dict:
        """Lässt syncScannen laufen, bis es endet. Die Uhr springt mit jeder Wartezeit (setTimeout) vor. Rückgabe: Meldung im Feld, Dauer in s, ob gekoppelt wurde."""
        s = lesen("seiten/sync.js")
        anfang = s.index("let scanStrom = null;")
        ende = s.index("// Zeigt einen Kopplungs-Code an")
        prog = "\n".join([
            "let jetzt = 0, gekoppelt = 0, kameraAus = 0;",
            "const Datum = {now: () => jetzt}; const warte = (f, ms) => { jetzt += ms; Promise.resolve().then(f); };",
            "const box = {innerHTML: ''}; const video = {videoWidth: 640, videoHeight: 480, hidden: true, srcObject: null, play: async () => {}};",
            "const code = {value: ''};",
            "const el = {'#sync-kp-meldung': box, '#sync-video': video, '#sync-code': code}; const $ = s => el[s];",
            "const syncBox = () => box; const meldung = t => `<div class=\"fehler\">${t}</div>`; const syncKoppelnAnnehmen = () => { gekoppelt++; };",
            "const window = {ZeiterfassungHuelle: {qrLesen: () => " + json.dumps(code) + "}};",
            "const navigator = {mediaDevices: {getUserMedia: async () => ({getTracks: () => [{stop: () => { kameraAus++; }}]})}};",
            "const document = {createElement: () => ({width: 0, height: 0, getContext: () => ({drawImage() {}, getImageData: (x, y, b, h) => ({data: new Uint8ClampedArray(b * h * 4)})})})};",
            "(async (Date, setTimeout) => {",
            s[anfang:ende],
            "await syncScannen();",
            "console.log(JSON.stringify({meldung: box.innerHTML, sekunden: jetzt / 1000, gekoppelt, kameraAus}));",
            "})(Datum, warte);"])
        return node_json(prog)

    def test_gueltiger_code_koppelt_sofort(self):
        """Gegenprobe: 16 Zeichen koppeln gleich, ohne Meldung."""
        aus = self._lauf("ABCD-EFGH-IJKL-MNOP")
        self.assertEqual(aus["gekoppelt"], 1)
        self.assertEqual(aus["meldung"], "")
        self.assertLess(aus["sekunden"], 2)

    def test_fremder_code_meldet_sich_binnen_zehn_sekunden(self):
        """Ein QR-Text ohne 16 Zeichen (etwa ein kurzes Wort): Das Lesen endet mit einer Meldung, nicht erst nach 60 s und still."""
        aus = self._lauf("hallo")
        self.assertEqual(aus["gekoppelt"], 0)
        self.assertNotEqual(aus["meldung"], "", "stilles Ende ohne Meldung")
        self.assertLessEqual(aus["sekunden"], 10, "das Lesen läuft weiter bis zur Frist")
        self.assertEqual(aus["kameraAus"], 1)

    def test_ohne_jeden_code_endet_es_mit_meldung(self):
        """Kein Code im Bild: Nach der Frist (60 s) steht eine Meldung, die Kamera ist aus."""
        aus = self._lauf("")
        self.assertEqual(aus["kameraAus"], 1)
        self.assertNotEqual(aus["meldung"], "", "stilles Ende ohne Meldung")


@MIT_NODE
class BeginnInDerZukunft(unittest.TestCase):
    """Stempeluhr mit Beginn an einem künftigen Tag (Heute im Prüfaufbau: 18.11.2026, 12:00)."""
    ZUKUNFT = laeuft(beginn="07:30", datum="2026-11-19", sekunden=0)
    HEUTE = laeuft(beginn="07:30", datum="2026-11-18", sekunden=60)

    def test_hinweis_nennt_den_tag_und_die_korrektur(self):
        """Das Blatt sagt, dass der Beginn in der Zukunft liegt, und lässt das Ende leer."""
        for mitternacht in (False, True):
            konf = {"stempel_mitternacht": mitternacht}
            self.assertTrue(node("gehenNachtragen()", stempel=self.ZUKUNFT, konfig=konf))
            html = node("nachtragenHinweisHtml()", stempel=self.ZUKUNFT, konfig=konf)
            self.assertIn("19.11.2026", html)
            self.assertIn("in der Zukunft", html)
            self.assertIn("Beginn korrigieren", html)

    def test_beginn_korrigieren_geht_immer_gehen_vergessen_fragt_nicht(self):
        """Auch ohne die Regel „über Mitternacht“ darf der Beginn korrigiert werden; die Rückfrage „Gehen vergessen?“ stört dabei nicht."""
        for mitternacht in (False, True):
            konf = {"stempel_mitternacht": mitternacht}
            self.assertTrue(node("beginnKorrigierbar()", stempel=self.ZUKUNFT, konfig=konf))
            self.assertFalse(node("gehenVergessen()", stempel=self.ZUKUNFT, konfig=konf))

    def test_nach_der_korrektur_gilt_der_normale_ablauf(self):
        """Der Dienst legt den Beginn auf heute: Kein Hinweis mehr, Ende wird mit „jetzt“ vorbelegt, Gehen ist nicht mehr „nachtragen“."""
        self.assertFalse(node("gehenNachtragen()", stempel=self.HEUTE))
        self.assertEqual(node("nachtragenHinweisHtml()", stempel=self.HEUTE), "")
        self.assertTrue(node("beginnKorrigierbar()", stempel=self.HEUTE))
        self.assertEqual(node("gehenText({ende: '2026-11-18T16:05:00', gebucht: '08:05', pause_min: 30})", stempel=self.HEUTE),
                         "Gehen um 16:05 Uhr gebucht · 08:05 Std. (Pause 00:30).")

    def test_gehen_buchung_am_selben_tag_nichts_gebucht(self):
        """Kommen und Gehen in derselben Minute (0 Minuten): „Nichts gebucht“, nie „00:00 Std.“."""
        self.assertEqual(node("gehenText({leer: true})", stempel=self.HEUTE), "Nichts gebucht: Kommen und Gehen in derselben Minute.")

    def test_beginn_um_mitternacht_gilt_nicht_als_zukunft(self):
        """Beginn heute 00:00 (Mitternacht): Der Tag ist heute, also keine Zukunft und kein Nachtragen."""
        mitternacht = laeuft(beginn="00:00", datum="2026-11-18", sekunden=12 * 3600)
        self.assertFalse(node("beginnKuenftig()", stempel=mitternacht))
        self.assertFalse(node("gehenNachtragen()", stempel=mitternacht))


@MIT_NODE
class SpeicherVoll(unittest.TestCase):
    """Speicher des Browsers voll oder gesperrt: kein stiller Verlust (kern.js, grundlage.js)."""

    def test_kern_antwortet_mit_507_und_text_statt_erfolg(self):
        """Scheitert das Festschreiben, kommt nicht die normale Antwort, sondern 507 mit der Meldung (kein 503: das hieße „Neu laden“ und verwürfe die Eingabe)."""
        k = _mobil("kern.js")
        self.assertIn("SPEICHER_VOLL_STATUS = 507", k)
        beantworten = block(k, "async function beantworten(")
        self.assertIn("catch (e) { console.error(\"Festschreiben:\", e); return speicherVoll(); }", beantworten)
        self.assertLess(beantworten.index("dateisystemSichern(false)"), beantworten.index("return { status, kopf"))

    def test_meldung_erreicht_die_person_ohne_technik(self):
        """api() reicht den Text des 507 als Fehlermeldung weiter; er nennt Ursache und nächsten Schritt und keine interne Angabe."""
        k = _mobil("kern.js")
        text = next(z for z in k.splitlines() if z.startswith("const SPEICHER_VOLL ="))
        self.assertIn("Platz schaffen", text)
        for technik in ("Quota", "IndexedDB", "Exception", "undefined"):
            self.assertNotIn(technik, text)
        aus = ApiAntwort.api("POST", "/tag", {"datum": "2027-02-01"}, status=507, koerper={"fehler": "Nicht dauerhaft gespeichert: Platz schaffen"})
        self.assertEqual(aus["status"], 507)
        self.assertIn("Platz schaffen", aus["meldung"])


@MIT_NODE
class ZweiFenster(unittest.TestCase):
    """Installierte App und Tab (oder zwei Tabs) gleichzeitig: nur ein Fenster arbeitet mit der Datenbank (start.js)."""

    def test_sperre_kommt_vor_dem_rechenkern_und_wird_nie_freigegeben(self):
        """Die Sperre wird vor dem Start des Rechenkerns genommen, bei „nicht frei“ endet der Start mit einer Meldung, und die Sperre bleibt bis zum Schließen."""
        s = _mobil("start.js")
        sperre = s.index('navigator.locks.request("zeiterfassung-daten"')
        self.assertIn("ifAvailable: true", s[sperre:sperre + 120])
        self.assertIn("new Promise(() => {})", s[sperre:sperre + 260])              # nie fertig: gehalten bis das Fenster zugeht
        meldung = s.index("schon in einem anderen Fenster offen")
        kern = s.index("const bereit = kernStarten(person)")
        self.assertLess(sperre, kern)
        self.assertLess(meldung, kern)

    def test_sperrname_ist_fuer_alle_fenster_gleich(self):
        """Der Name der Sperre steht nur einmal im Quelltext (kein zweiter Name, der die Sperre umgeht)."""
        self.assertEqual(_mobil("start.js").count("zeiterfassung-daten"), 1)


def _sw_lauf(szenario: str) -> dict:
    """Lädt mobil/web/sw.js mit Attrappen (Lager, Netz, Uhr) und führt szenario (JS, async) aus. Rückgabe: was es mit console.log(JSON) ausgibt."""
    sw = _mobil("sw.js")
    prog = r"""
const crypto = require('node:crypto');
const summe = t => crypto.createHash('sha256').update(t).digest('hex').slice(0, 16);
const lager = new Map(); const netz = {aus: false, abbruch: null, aufrufe: [], inhalt: {}};
const caches = {
  async open(n) { if (!lager.has(n)) lager.set(n, new Map()); const l = lager.get(n); return {async match(k) { return l.get(k)?.clone(); }, async put(k, a) { l.set(k, a.clone()); }}; },
  async keys() { return [...lager.keys()]; }, async delete(n) { return lager.delete(n); },
  async match(k) { for (const l of lager.values()) if (l.has(k)) return l.get(k).clone(); }
};
const holen = async url => { const d = String(url).split('/').pop() || 'index.html'; netz.aufrufe.push(d);
  if (netz.aus) throw new TypeError('Failed to fetch'); if (netz.abbruch === d) throw new Error('Abbruch'); const t = netz.inhalt[d]; return t === undefined ? new Response('', {status: 404}) : new Response(t); };
const handler = {}; const selbst = {location: {href: 'https://x.test/app/sw.js'}, addEventListener: (a, f) => { handler[a] = f; }, skipWaiting() {}, clients: {claim: async () => {}}};
const DATEI_TEXT = {'index.html': '<script src="start.js?v=2.0"></script>', 'start.js': 'a', 'kern.js': 'b', 'app.zip': 'c'};
const dateien = Object.fromEntries(Object.entries(DATEI_TEXT).map(([d, t]) => [d, summe(t)]));
const quelle = __QUELLE__.replace('__VERSION__', '2.0').replace('__DATEIEN__', JSON.stringify(dateien));
const lade = new Function('self', 'caches', 'fetch', quelle + '\nreturn {einlagern, einlagernMitFrist, LAGER, lagerName};');
const sw = lade(selbst, caches, holen);
Object.assign(netz.inhalt, DATEI_TEXT);
const activate = () => { let p; handler.activate({waitUntil: x => { p = x; }}); return p; };
(async () => {
__SZENARIO__
})().catch(e => { console.log(JSON.stringify({ausnahme: String(e && e.message || e)})); });
"""
    prog = prog.replace("__QUELLE__", json.dumps(sw)).replace("__SZENARIO__", szenario)
    return node_json(prog)


@MIT_NODE
class NeueVersion(unittest.TestCase):
    """Dienst-Skript der Web-App (mobil/web/sw.js): Wechsel der Version ohne Datenverlust und ohne halbe Fassung."""

    def test_abgebrochener_download_laesst_die_alte_version_unberuehrt(self):
        """Bricht ein Download mitten im Einlagern ab, scheitert die Installation; das Lager der alten Version bleibt vollständig und wird nicht gelöscht."""
        aus = _sw_lauf("""
          const alt = await caches.open('zeiterfassung-1.0'); await alt.put('/app/start.js?h=alt', new Response('alt'));
          netz.abbruch = 'app.zip';
          let fehler = ''; try { await sw.einlagernMitFrist(); } catch (e) { fehler = e.message; }
          console.log(JSON.stringify({fehler, lager: [...lager.keys()], alt: [...lager.get('zeiterfassung-1.0').keys()]}));""")
        self.assertNotEqual(aus["fehler"], "")
        self.assertEqual(aus["alt"], ["/app/start.js?h=alt"])

    def test_falsche_summe_wird_nie_eingelagert(self):
        """Eine beschädigte Übertragung (Inhalt passt nicht zur Summe aus dem Bau) bricht die Installation ab und liegt nicht im neuen Lager."""
        aus = _sw_lauf("""
          netz.inhalt['app.zip'] = 'kaputt';
          let fehler = ''; try { await sw.einlagernMitFrist(); } catch (e) { fehler = e.message; }
          const neu = lager.get(sw.LAGER); const schluessel = [...neu.keys()].filter(k => k.includes('app.zip'));
          console.log(JSON.stringify({fehler, schluessel}));""")
        self.assertIn("Prüfsumme", aus["fehler"])
        self.assertEqual(aus["schluessel"], [])

    def test_verfaelschter_alter_eintrag_wird_nicht_uebernommen(self):
        """Steht im alten Lager unter dem Namen der Datei ein anderer Inhalt, holt die neue Version die Datei aus dem Netz."""
        aus = _sw_lauf("""
          const alt = await caches.open('zeiterfassung-1.0'); await alt.put(sw.lagerName('start.js'), new Response('FREMD'));
          await sw.einlagernMitFrist();
          const neu = await caches.open(sw.LAGER); const a = await neu.match(sw.lagerName('start.js'));
          console.log(JSON.stringify({text: await a.text(), aufrufe: netz.aufrufe.filter(d => d === 'start.js').length}));""")
        self.assertEqual(aus["text"], "a")
        self.assertEqual(aus["aufrufe"], 1)

    def test_unveraenderte_datei_kommt_aus_dem_alten_lager(self):
        """Eine unveränderte, richtige Datei wird nicht noch einmal geladen (der Rechenkern ist rund 9 MB)."""
        aus = _sw_lauf("""
          const alt = await caches.open('zeiterfassung-1.0'); await alt.put(sw.lagerName('app.zip'), new Response('c'));
          await sw.einlagernMitFrist();
          console.log(JSON.stringify({geholt: netz.aufrufe.includes('app.zip')}));""")
        self.assertFalse(aus["geholt"])

    def test_zweiter_versuch_nach_abbruch_setzt_fort(self):
        """Nach einem Abbruch klappt der nächste Versuch."""
        aus = _sw_lauf("""
          netz.abbruch = 'app.zip'; try { await sw.einlagernMitFrist(); } catch (e) {}
          netz.abbruch = null; netz.aufrufe.length = 0;
          await sw.einlagernMitFrist();
          console.log(JSON.stringify({aufrufe: netz.aufrufe, voll: lager.get(sw.LAGER).size}));""")
        self.assertEqual(aus["voll"], 4)
        self.assertIn("app.zip", aus["aufrufe"])

    def test_ohne_netz_scheitert_die_installation_und_nichts_wird_geloescht(self):
        """Netz weg beim Einlagern: Fehler, altes Lager bleibt, das Gerät behält die laufende Version."""
        aus = _sw_lauf("""
          const alt = await caches.open('zeiterfassung-1.0'); await alt.put('x', new Response('alt'));
          netz.aus = true; let fehler = ''; try { await sw.einlagernMitFrist(); } catch (e) { fehler = e.message; }
          console.log(JSON.stringify({fehler, alt: lager.has('zeiterfassung-1.0')}));""")
        self.assertNotEqual(aus["fehler"], "")
        self.assertTrue(aus["alt"])

    def test_aktivieren_raeumt_nur_eigene_alte_lager(self):
        """Alte Lager „zeiterfassung-<Version>“ gehen, das Lager der Server-Oberfläche und fremde Namen bleiben."""
        aus = _sw_lauf("""
          for (const n of ['zeiterfassung-1.0', 'zeiterfassung-0.9', 'zeiterfassung-oberflaeche', 'fremd', 'zeiterfassung-2.0']) await caches.open(n);
          await activate();
          console.log(JSON.stringify([...lager.keys()].sort()));""")
        self.assertEqual(aus, ["fremd", "zeiterfassung-2.0", "zeiterfassung-oberflaeche"])

    def test_daten_nie_im_zwischenspeicher(self):
        """Das Dienst-Skript legt nichts aus „api/“ im Lager ab: Einträge der Person stehen nur im Rechenkern."""
        sw = _mobil("sw.js")
        fetch = block(sw, 'self.addEventListener("fetch"')
        self.assertIn('datei.startsWith("api/")', fetch)
        self.assertNotIn("put(", fetch)


@MIT_NODE
class ApiAntwort(unittest.TestCase):
    """api() (grundlage.js): Störungen beim Sprechen mit dem Dienst oder dem Rechenkern."""

    @staticmethod
    def api(methode: str, pfad: str, body: dict = None, status: int = 200, koerper=None, text: str = None, netz_weg: bool = False, zweimal: bool = False) -> dict:
        """Ruft api() mit einer Attrappe von fetch auf. Rückgabe: Status und Meldung des Fehlers (leer bei Erfolg), Ergebnis, Zahl der Anfragen und offene Schreibzugriffe.
        koerper: JSON der Antwort; text: Rohtext statt JSON (abgeschnitten, HTML); netz_weg: fetch scheitert; zweimal: nach dem Fehler noch einmal mit heiler Antwort."""
        g = lesen("grundlage.js")
        prog = "\n".join([
            "let anfragen = 0; let zustand = " + json.dumps({"status": status, "koerper": koerper, "text": text, "netz_weg": netz_weg}) + ";",
            "globalThis.document = {body: {dataset: {}}};",
            "globalThis.fetch = async () => { anfragen++; if (zustand.netz_weg) throw new TypeError('Failed to fetch');",
            "  return {ok: zustand.status < 400, status: zustand.status, headers: {get: () => null},",
            "    json: async () => { if (zustand.text !== null) return JSON.parse(zustand.text); return zustand.koerper; }}; };",
            "let EIGENE_AENDERUNG_BIS = 0, GELADEN = '', ADMIN = false, BENUTZER = '', MAIL = '';",
            "const $ = () => ({dataset: {}}); const abmeldenKnopf = () => {}, neueVersionMelden = () => {}, fehlerMerken = () => {}, syncBald = () => {};",
            "const EIGENE_GILT_MS = 10000;",
            _zeilen(g, "let SCHREIBEN_OFFEN", "let NEUE_VERSION", "const KEINE_VERBINDUNG", "const ANTWORT_UNLESBAR", "const KOPF_DIENST", "const RUECKGAENGIG_ENDE", "const VORSCHAU_ENDE",
                    "const VORSCHAU_SPERRE", "const NICHT_BEREIT_STATUS", "const FEHLER_SPEICHER"),
            block(g, "function eingabeGespeichert("), block(g, "async function api("),
            "(async () => { const aus = {status: 0, meldung: '', ergebnis: null, ohneNetz: false};",
            f"  try {{ aus.ergebnis = await api({json.dumps(methode)}, {json.dumps(pfad)}, {json.dumps(body)}); }}",
            "  catch (e) { aus.status = e.status || 0; aus.meldung = e.message; aus.ohneNetz = !!e.ohneNetz; }",
            "  aus.anfragen = anfragen; aus.offen = SCHREIBEN_OFFEN;",
            "  if (" + ("true" if zweimal else "false") + ") { zustand = {status: 200, koerper: {ok: true}, text: null, netz_weg: false};"
            " aus.zweiter = await api(" + json.dumps(methode) + ", " + json.dumps(pfad) + ", " + json.dumps(body) + "); aus.anfragen = anfragen; }",
            "  console.log(JSON.stringify(aus)); })();"])
        return node_json(prog)

    def test_fehlerstatus_liefern_den_text_des_dienstes(self):
        """401, 403, 404, 409, 429 und 5xx werfen einen Fehler mit Status und deutschem Text; kein Erfolg, kein Echo der Anfrage."""
        for status in (401, 403, 404, 409, 429, 500, 502, 504):
            with self.subTest(status=status):
                aus = self.api("POST", "/abgleich", {"geheim": "TOKEN-XYZ"}, status=status, koerper={"fehler": "Bitte später noch einmal."})
                self.assertEqual(aus["status"], status)
                self.assertEqual(aus["meldung"], "Bitte später noch einmal.")
                self.assertEqual(aus["offen"], 0)
                self.assertIsNone(aus["ergebnis"])

    def test_antwort_ohne_text_gibt_kurzen_satz_ohne_inhalt_der_seite(self):
        """Eine Fehlerseite eines Vermittlers (HTML statt JSON) wird nie als Meldung gezeigt."""
        for status in (502, 503, 504):
            with self.subTest(status=status):
                aus = self.api("PUT", "/tag", {"datum": "2027-01-01"}, status=status, text="<html><body>Bad Gateway nginx/1.2.3 intern</body></html>")
                self.assertEqual(aus["status"], status)
                self.assertNotIn("<", aus["meldung"])
                self.assertNotIn("nginx", aus["meldung"])
                self.assertNotEqual(aus["meldung"], "")

    def test_netz_weg_meldet_verstaendlich_und_zaehlt_sauber(self):
        """Netz weg mitten im Senden: deutsche Meldung (nicht „Failed to fetch“), offene Schreibzugriffe zurück auf 0, nur eine Anfrage."""
        aus = self.api("POST", "/abgleich", {}, netz_weg=True)
        self.assertTrue(aus["ohneNetz"])
        self.assertIn("Keine Verbindung", aus["meldung"])
        self.assertNotIn("fetch", aus["meldung"])
        self.assertEqual(aus["offen"], 0)
        self.assertEqual(aus["anfragen"], 1)

    def test_erneuter_versuch_nach_fehler_klappt_und_sendet_nichts_doppelt(self):
        """Nach einem Fehler geht dieselbe Anfrage noch einmal durch; insgesamt genau zwei Anfragen, die erste ohne Wirkung."""
        aus = self.api("POST", "/abgleich", {}, status=503, koerper={"fehler": "Nicht bereit."}, zweimal=True)
        self.assertEqual(aus["status"], 503)
        self.assertEqual(aus["zweiter"], {"ok": True})
        self.assertEqual(aus["anfragen"], 2)

    def test_abgeschnittene_antwort_ist_kein_erfolg(self):
        """Eine Antwort mit Status 200, deren JSON abgeschnitten ist: Schreibzugriff meldet einen Fehler statt eines leeren Erfolgs (sonst „Eingelesen und synchronisiert“ ohne Beleg)."""
        aus = self.api("POST", "/abgleich/einlesen", {"name": "x"}, text='{"github": tr')
        self.assertIn("unvollständig", aus["meldung"])
        self.assertEqual(aus["offen"], 0)
        self.assertIsNone(aus["ergebnis"])


@MIT_NODE
class SyncMeldung(unittest.TestCase):
    """syncSenden (sync.js): Ein Fehler steht im Meldungsfeld, getippte Eingaben bleiben, der nächste Versuch läuft."""

    def test_fehler_steht_im_feld_und_sperrt_nichts(self):
        """Fehler beim Sync: Meldung im Feld, Rückgabe false, Karte nicht neu gezeichnet; danach klappt derselbe Aufruf."""
        s = lesen("seiten/sync.js")
        prog = "\n".join([
            "let aufrufe = 0, karte = 0, antwortet = false, WIEDERHOLEN_KENNUNG = 'wieder', PLATTFORM = 'browser', STAFFEL = [1];",
            "const box = {innerHTML: '', scrollIntoView() {}}; const el = {'#sync-meldung': box};",
            "const $ = s => el[s]; const esc = t => String(t); const seitenCacheLeeren = () => {}; const githubNochmal = () => {};",
            "const formFehler = (b, t) => { b.innerHTML = '<fehler>' + t + '</fehler>'; };",
            "const syncKarte = async () => { karte++; };",
            "async function api() { aufrufe++; if (!antwortet) { const e = new Error('Der Server ist gerade nicht erreichbar.'); e.status = 503; throw e; } return {hinweis: 'Fertig.'}; }",
            block(s, "async function syncSenden("), "const syncBox = feld => (feld && $(feld)) || $('#sync-meldung');",
            "(async () => { const a = await syncSenden('POST', '/abgleich', {}, 'ok'); const m1 = box.innerHTML, k1 = karte; antwortet = true;",
            "  const b = await syncSenden('POST', '/abgleich', {}, 'ok');",
            "  console.log(JSON.stringify({a, b, m1, k1, aufrufe, k2: karte})); })();"])
        aus = node_json(prog)
        self.assertFalse(aus["a"])
        self.assertIn("nicht erreichbar", aus["m1"])
        self.assertEqual(aus["k1"], 0, "Karte neu gezeichnet: getippte Eingaben gingen verloren")
        self.assertTrue(aus["b"])
        self.assertEqual(aus["aufrufe"], 2)
        self.assertEqual(aus["k2"], 1, "nach Erfolg zeichnet die Karte den neuen Stand")


if __name__ == "__main__":
    unittest.main()
