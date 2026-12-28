# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 8, Web-App ohne Server (Fehlersuche 26.12.2026, nur erfundene Daten, kein Netz, kein App-Code geändert).

Punkt 1 der Übergabe aus Durchgang 7: Antwortet GitHub nie, soll syncBald nach einer Änderung keinen weiteren automatischen Sync anstoßen, solange ein
Zeitgeber der Staffel (1/5/15 min) wartet; die Änderung geht dann mit dem Staffelversuch hinaus. Geprüft mit den echten Funktionen aus grundlage.js
(wiederholer, githubNochmal, githubSync, syncBald, syncNachAenderung, vorDemVerbergen, githubAutomatik, netzZurueck) in node mit virtueller Uhr:
- Fünf Änderungen hintereinander bei nie antwortendem GitHub: nur der erste Hänger bleibt (ein Sync), danach höchstens der Staffelversuch.
- Nichts geht verloren und nichts bleibt hängen: Ende der Staffel, Sync von Hand, Takt, Rückkehr, Ereignis online, Verbergen, Fehler mit Eingreifen,
  Staffelschritt bei verborgener Seite, Erfolg setzt die Staffel zurück.
Gegenprobe zu den Rechenwerten (Jahresläufe, Jahreswechsel bei offener Seite, Sync zweier Geräte) liefern test_dbg8_2612_jahr und test_gegen_dbg8_2612_jahr."""
import json
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
STAFFEL_S = [60, 300, 900]                           # wie sync.WIEDERHOLEN_NACH in Sekunden
HAENGER_S = 15                                       # so lange hält ein nie antwortender Sync den Rechenkern auf (Frist, Durchgang 5)
WEG, OK, EINGREIFEN = "weg", "ok", "eingreifen"

# Virtuelle Uhr: setTimeout/setInterval laufen nur in vor(ms); POSTs auf /abgleich/jetzt werden mit Zeit und Körper aufgezeichnet.
RAHMEN = r"""
let JETZT = 0, ID = 0, ZEITGEBER = [], TAKT = null;
const POSTS = [], ZUR = [], DAUER = [];
let MODUS = "weg", VERBORGEN = false, AENDERUNGEN = [], GESENDET_BIS = -1;
const PLATTFORM = "browser", LETZTER_OFFEN = false, SYNC_TAKT = 600000, SYNC_BALD_MS = 5000, SERVERFEHLER_AB = 500, NETZ = false, KEINE_ABLAGE = true;
let rueckId = null;
const syncErlaubt = () => true, syncSymbol = () => {}, uebernommenZeigen = () => {}, netzSync = () => {}, modulAn = () => true, letzterNachholen = () => {};
const rueckSchliessen = async () => { rueckId = null; };
const speicher = {l: (k, v) => v}, ohneNetz = () => false;
const document = {get hidden() { return VERBORGEN; }};
let STAFFEL = [60, 300, 900];
const api = async (methode, pfad, koerper) => {
  if (methode === "GET") return {github: true, passwort: true};
  POSTS.push({t: JETZT, koerper});
  if (MODUS === "weg") return {unerreicht: true, letzter: {ok: false}};
  if (MODUS === "eingreifen") { const e = new Error("401"); e.status = 401; throw e; }
  GESENDET_BIS = AENDERUNGEN.length ? AENDERUNGEN[AENDERUNGEN.length - 1] : -1;
  return {letzter: {ok: true}};
};
const setTimeout = (f, ms) => { const id = ++ID; ZEITGEBER.push({id, an: JETZT + ms, f}); return id; };
const clearTimeout = id => { ZEITGEBER = ZEITGEBER.filter(z => z.id !== id); };
const setInterval = (f, ms) => { TAKT = f; return 0; };
const zurueckGedrosselt = f => { ZUR.push(f); };
const ruhe = () => new Promise(r => setImmediate(r));
// Lässt die Zeit um ms vorrücken und führt fällige Zeitgeber der Reihe nach aus.
async function vor(ms) {
  const ende = JETZT + ms;
  for (;;) {
    ZEITGEBER.sort((a, b) => a.an - b.an);
    const z = ZEITGEBER[0];
    if (!z || z.an > ende) break;
    ZEITGEBER.shift(); JETZT = Math.max(JETZT, z.an); z.f(); await ruhe(); await ruhe();
  }
  JETZT = ende; await ruhe();
}
// Eine Änderung des Benutzers: wie api() in app.js nach einem Schreibzugriff (syncBald).
function aenderung() { AENDERUNGEN.push(JETZT); syncBald(); }
const nachStaffel = () => ZEITGEBER.length;
"""


def _programm(szenario: str) -> str:
    """Setzt Rahmen, die echten Funktionen aus grundlage.js (von wiederholer bis zur Ablage des Servers, dazu netzZurueck) und das Szenario zusammen."""
    js = lesen("grundlage.js")
    echt = js[js.index("function wiederholer("):js.index("// ---- Web-App ohne Server")]
    return "\n".join([RAHMEN, echt, block(js, "function netzZurueck("), f"(async () => {{ {szenario}\n}})().catch(e => {{ console.error(e); process.exit(1); }});"])


def lauf(szenario: str) -> dict:
    """Führt das Szenario in node aus; es gibt am Ende ein JSON-Objekt mit POSTS und weiteren Werten aus."""
    return node_json(_programm(szenario), letzte_zeile=True)


# Fünf Änderungen im Abstand von 10 s: Rückgabe sind die Syncs in den ersten 50 s und alle bis 130 s.
FUENF = """
MODUS = "weg";
for (let i = 0; i < 5; i++) { aenderung(); await vor(10000); }
const bis50 = POSTS.length;
await vor(80000);
console.log(JSON.stringify({POSTS, bis50, wartet: nachStaffel(), unversendet: AENDERUNGEN.length && GESENDET_BIS < AENDERUNGEN[AENDERUNGEN.length - 1]}));
"""


@MIT_NODE
class AutoSyncBeiStaffel(unittest.TestCase):
    """Punkt 1: Solange ein Zeitgeber der Staffel wartet, stößt eine Änderung keinen weiteren automatischen Sync an."""

    def test_fuenf_aenderungen_ein_haenger_statt_fuenf(self):
        e = lauf(FUENF)
        self.assertEqual(e["bis50"], 1, f"Nur der erste Sync je Störung geht hinaus, die weiteren vier Änderungen warten auf die Staffel: {e['POSTS']}")
        self.assertLessEqual(e["bis50"] * HAENGER_S, 20, "höchstens ein Sync je Störung")

    def test_aenderungen_gehen_mit_dem_staffelversuch_hinaus(self):
        e = lauf(FUENF)
        self.assertEqual(len(e["POSTS"]), 2, f"erster Sync plus Staffelversuch nach 1 min, nichts dazwischen: {e['POSTS']}")
        zweiter = e["POSTS"][1]
        self.assertGreaterEqual(zweiter["t"], 60000 + 5000 - 1, "Staffelversuch erst nach der ersten Stufe (60 s)")
        self.assertEqual(zweiter["koerper"], {"automatik": True}, "der Staffelversuch ist ein automatischer Sync")

    def test_wartender_zeitgeber_ist_nach_dem_staffelversuch_neu_geplant(self):
        e = lauf(FUENF)
        self.assertEqual(e["wartet"], 1, "nach dem zweiten Fehlschlag wartet genau ein Zeitgeber (5 min)")

    def test_geht_die_aenderung_im_staffelversuch_hinaus(self):
        e = lauf("""
MODUS = "weg";
for (let i = 0; i < 5; i++) { aenderung(); await vor(10000); }
MODUS = "ok";
await vor(70000);
console.log(JSON.stringify({POSTS, unversendet: GESENDET_BIS < AENDERUNGEN[AENDERUNGEN.length - 1], wartet: nachStaffel()}));
""")
        self.assertFalse(e["unversendet"], f"keine Änderung geht verloren: {e}")
        self.assertEqual(e["wartet"], 0, "nach dem Erfolg wartet kein Zeitgeber mehr")

    def test_nach_erfolg_ist_die_staffel_zurueckgesetzt_und_aenderungen_gehen_wieder_sofort_hinaus(self):
        e = lauf("""
MODUS = "weg"; aenderung(); await vor(6000);
MODUS = "ok"; await vor(60000);
const davor = POSTS.length;
aenderung(); await vor(6000);
const zweite = POSTS.length - davor;
aenderung(); await vor(6000);
console.log(JSON.stringify({zweite, dritte: POSTS.length - davor - zweite, ok: GESENDET_BIS === AENDERUNGEN[AENDERUNGEN.length - 1]}));
""")
        self.assertEqual((e["zweite"], e["dritte"]), (1, 1), e)
        self.assertTrue(e["ok"], e)


@MIT_NODE
class NichtsHaengtOderGehtVerloren(unittest.TestCase):
    """Alle anderen Wege zum Sync laufen auch bei wartender Staffel sofort; das Ende der Staffel lässt keinen toten Zustand zurück."""

    WARTEND = 'MODUS = "weg"; aenderung(); await vor(6000); const n0 = POSTS.length; if (nachStaffel() !== 1) throw new Error("Zeitgeber fehlt");\n'

    def test_ende_der_staffel_danach_wartet_kein_zeitgeber_und_aenderungen_gehen_hinaus(self):
        e = lauf(f"""
MODUS = "weg"; aenderung(); await vor(6000);
await vor({sum(STAFFEL_S) * 1000 + 1000});
const nachStaffelEnde = nachStaffel(), n = POSTS.length;
aenderung(); await vor(6000);
console.log(JSON.stringify({{nachStaffelEnde, n, danach: POSTS.length - n}}));
""")
        self.assertEqual(e["n"], 1 + len(STAFFEL_S), "erster Sync plus drei Staffelschritte")
        self.assertEqual(e["nachStaffelEnde"], 0, "nach dem letzten Versuch wartet kein Zeitgeber mehr")
        self.assertEqual(e["danach"], 1, "eine Änderung nach dem Ende der Staffel geht wieder 5 s später hinaus")

    def test_von_hand_geht_immer_sofort(self):
        e = lauf(self.WARTEND + 'await githubSync(true); console.log(JSON.stringify({neu: POSTS.slice(n0)}));')
        self.assertEqual([p["koerper"] for p in e["neu"]], [{}], e)

    def test_takt_und_rueckkehr_und_online_gehen_sofort(self):
        e = lauf(self.WARTEND + """
githubAutomatik(); await ruhe(); const n1 = POSTS.length;      // Öffnen
await TAKT(); await ruhe(); const takt = POSTS.length - n1;
await ZUR[0](); await ruhe(); const rueck = POSTS.length - n1 - takt;
netzZurueck(); await ruhe(); const online = POSTS.length - n1 - takt - rueck;
console.log(JSON.stringify({offen: n1 - n0, takt, rueck, online}));
""")
        self.assertEqual(e, {"offen": 1, "takt": 1, "rueck": 1, "online": 1}, "jeder Weg fragt GitHub selbst, die Staffel hält ihn nicht auf")

    def test_vor_dem_verbergen_geht_eine_wartende_aenderung_sofort_hinaus(self):
        e = lauf(self.WARTEND + """
aenderung(); VERBORGEN = true;
await vorDemVerbergen({type: "visibilitychange"}); await ruhe();
console.log(JSON.stringify({neu: POSTS.slice(n0)}));
""")
        self.assertEqual(len(e["neu"]), 1, "Im Hintergrund hält der Browser Zeitgeber an: die Änderung muss jetzt hinaus")

    def test_pagehide_mit_wartender_aenderung_geht_hinaus(self):
        e = lauf(self.WARTEND + """
aenderung(); await vorDemVerbergen({type: "pagehide"}); await ruhe();
console.log(JSON.stringify({neu: POSTS.slice(n0)}));
""")
        self.assertEqual(len(e["neu"]), 1, e)

    def test_staffelschritt_bei_verborgener_seite_laesst_nichts_haengen(self):
        e = lauf("""
MODUS = "weg"; aenderung(); await vor(6000);
VERBORGEN = true; await vor(61000);                              // Staffelzeitgeber läuft ab, die Seite ist verborgen: kein Sync
const verborgen = POSTS.length;
VERBORGEN = false; MODUS = "ok";
aenderung(); await vor(6000);
console.log(JSON.stringify({verborgen, neu: POSTS.length - verborgen, ok: GESENDET_BIS === AENDERUNGEN[AENDERUNGEN.length - 1]}));
""")
        self.assertEqual(e["verborgen"], 1, e)
        self.assertEqual(e["neu"], 1, f"Ein abgelaufener, ungenutzter Staffelschritt darf spätere Änderungen nicht für immer zurückhalten: {e}")
        self.assertTrue(e["ok"], e)

    def test_fehler_der_eingreifen_braucht_haelt_keine_aenderung_zurueck(self):
        e = lauf("""
MODUS = "eingreifen";
for (let i = 0; i < 3; i++) { aenderung(); await vor(6000); }
console.log(JSON.stringify({n: POSTS.length, wartet: nachStaffel()}));
""")
        self.assertEqual((e["n"], e["wartet"]), (3, 0), "401 beginnt keine Staffel: jede Änderung geht hinaus")

    def test_mehrere_aenderungen_im_fenster_ergeben_einen_sync(self):
        e = lauf('MODUS = "ok"; for (let i = 0; i < 4; i++) { aenderung(); await vor(2000); } await vor(6000); console.log(JSON.stringify({n: POSTS.length}));')
        self.assertEqual(e["n"], 1)

    def test_staffel_hat_genau_drei_stufen(self):
        e = lauf(self.WARTEND + 'await vor(%d); console.log(JSON.stringify({n: POSTS.length - n0}));' % (sum(STAFFEL_S) * 1000))
        self.assertEqual(e["n"], len(STAFFEL_S), "genau die drei Stufen der Staffel, nicht mehr")


if __name__ == "__main__":
    unittest.main()
