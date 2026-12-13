# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 12.12.2026, unabhängig vom Bau geschrieben: Kachel „Gleitzeit“ der Übersicht.

N1: Bei laufender Stempeluhr läuft die Kachel „Gleitzeit“ mit wie „Heute“ und „Diese Woche“: der Saldo-Text und der letzte Punkt im Bild.
    Keine zweite Rechnung im Browser. Maßstab ist der Dienst: Was die Kachel bei laufender Uhr zeigt, muss genau das sein, was der Dienst nach
    „Gehen“ in derselben Minute liefert (GET /api/gleitzeit und GET /api/gleitzeit/verlauf). Wo „Gehen“ das Konto nicht ändert (Krank im Dienst,
    Wochenende, Feiertag), läuft die Kachel nicht.
N10: Die Kachel zeigt eine Skala: Stundenwerte links (oberste Stufe, Nulllinie, unterste Stufe) und den Zeitraum unten (erste und letzte KW
    oder Datum). Die Grenzen bleiben sichtbar, der Satz für den Screenreader (gzSatz) bleibt.

Aufbau: Jeder Fall läuft am echten Dienst-Code mit einer Wegwerf-Datenbank (nie die echte): Uhr starten, Antworten wie die Routen holen,
dann „Gehen“ und die Antworten erneut holen. Die Oberfläche läuft in Node mit allen Skripten und dem Ersatz-DOM aus test_gegen_taglive
(Sekundentakt aus anlauf.js). Lauf A: Kachel mit laufender Uhr eine Minute vor jetzt zeichnen, eine Minute takten. Lauf B: Kachel mit den
Antworten nach „Gehen“ ohne Uhr zeichnen. A muss B gleichen. Erfundene Tage, keine echten Daten.

Handrechnung Grundfall (ab Werk 40 h Mo–Fr = 480 je Tag, Bayern): Mo 16.11.2026 HO 08:00, Di 17.11. nichts, Mi 18.11. Uhr seit 07:30.
Konto vor dem Gehen: 0 − 480 (Di) − 480 (Mi) = −960 = −16:00. Gehen 12:00: 270 Minuten (unter 6 Stunden, keine Pause) → −690 = −11:30."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime, time, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from tests.test_gegen_taglive import oberflaeche  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from kern import bericht  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from routen.routen_bericht import BerichtRouten  # noqa: E402

# ---- Namen und Muster: an den Bau anpassen ------------------------------------------------------------------------------------
AUFRUF_KACHEL = "gleitzeitKachel(A.gz, A.gv, A.wo)"    # wie seiteStart die Kachel baut (überzählige Argumente stören nicht)
ZUSTAND_LAEUFT = "start-gleitzeit-laeuft"              # Design-Zustand „start/gleitzeit-laeuft“, wie pruef_design.mjs --liste ihn nennt
ZUSTAND_SKALA = "start-gleitzeit-skala"                # Design-Zustand „start/gleitzeit-skala“
ZUSTAENDE_NAMEN = ("start/gleitzeit-laeuft", "start/gleitzeit-skala")
CSS_DATEIEN = ["seiten/start.css", "bausteine/gleitzeit_verlauf.css", "grundlage.css"]   # dazu alle themen/*.css
# ---------------------------------------------------------------------------------------------------------------------------------

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
MO, MI = date(2026, 11, 16), date(2026, 11, 18)
GANZER_TAG = 480
WOCHEN_ZURUECK = 2                                     # Kachel: Verlauf der letzten 3 Wochen (gzZeitraum „woche“)
SCHRIFT = 12                                           # GZ_SCHRIFT: Schriftgröße der Achsentexte ohne Messung (Einheiten der viewBox)
ZEICHEN_EM = 0.6                                       # GZ_ZEICHEN_EM: geschätzte Breite je Zeichen

# insertBefore der Attrappe tut nichts: darum steht #stempel-banner schon in der Hülle (kachel()), sonst bricht stempelAnzeige ab.
# Nach der Regelarbeitszeit öffnet der Takt das Blatt „Gehen vergessen“; es gehört nicht zur Kachel, darum still (regelzeitPruefen).
# Ergänzungen am Ersatz-DOM: Neuzeichnen über outerHTML, viewBox und Schriftgröße, damit ein Bau, der das Bild austauscht, nicht an der Attrappe scheitert.
DOM_ERGAENZUNG = r"""
const __outer = Object.getOwnPropertyDescriptor(El.prototype, "outerHTML").get;
Object.defineProperty(El.prototype, "outerHTML", {get: __outer, set(h) {
  const p = this.parentElement; if (!p) return; const tmp = new El("x", {}, p); baue(String(h), tmp);
  tmp.kinder.forEach(k => { if (k instanceof El) k.parentElement = p; }); p.kinder.splice(p.kinder.indexOf(this), 1, ...tmp.kinder); }});
El.prototype.replaceWith = function (...n) { const p = this.parentElement; if (p) p.kinder.splice(p.kinder.indexOf(this), 1, ...n); };
El.prototype.insertAdjacentHTML = function (wo, h) { const tmp = new El("x", {}, this); baue(String(h), tmp);
  tmp.kinder.forEach(k => { if (k instanceof El) k.parentElement = this; }); this.kinder.push(...tmp.kinder); };
Object.defineProperty(El.prototype, "isConnected", {get() { let e = this; while (e.parentElement) e = e.parentElement; return e === BODY; }});
Object.defineProperty(El.prototype, "viewBox", {get() { const v = String(this.attrs.viewBox || "0 0 0 0").split(/\s+/).map(Number);
  return {baseVal: {x: v[0], y: v[1], width: v[2], height: v[3]}}; }});
globalThis.getComputedStyle = () => ({fontSize: "12px", getPropertyValue: () => ""});
regelzeitPruefen = async () => {};
"""

# Liest die Kachel „Gleitzeit“: großer Wert, Klasse des Saldos, Satz für den Screenreader, letzter Punkt (Kreis „heute“ und Ende der Linie), Bild.
KACHEL_LESEN = r"""
function kachelLesen() {
  const k = BODY.querySelector(".k-gleitzeit"); if (!k) return null;
  const wert = k.alle().find(e => /-w$/.test(e.id)), kreis = k.querySelector("circle.heute"), linie = k.querySelector("polyline.linie");
  const svg = k.querySelector("svg");
  return {wert: text(wert), klasse: wert ? wert.alle().map(e => e.className).join(" ") : "", sr: k.querySelectorAll(".sr").map(text).join(" "),
    cy: kreis ? kreis.attrs.cy : null, ende: linie ? String(linie.attrs.points).trim().split(/\s+/).at(-1) : null, svg: svg ? svg.outerHTML : "", html: k.outerHTML};
}
"""


def fest(tag: date):
    """date mit festem heute (für bericht.gleitzeit, das date.today() fragt)."""
    class Heute(date):
        """date mit heute = tag."""
        @classmethod
        def today(cls):
            """Der feste Tag."""
            return tag
    return Heute


def antworten(db, jetzt: datetime) -> dict:
    """Antworten des Dienstes zum Zeitpunkt jetzt wie die Routen: GET /api/gleitzeit, /api/woche/<J>/<KW>, /api/stempel und
    /api/gleitzeit/verlauf?von&bis mit dem Zeitraum der Kachel (Montag vor 2 Wochen bis heute, art „woche“ wie gleitzeitVerlauf)."""
    tag = jetzt.date()
    with mock.patch.object(bericht, "date", fest(tag)):
        gz = bericht.gleitzeit(db)
    kj, kw, _ = tag.isocalendar()
    von = tag - timedelta(days=tag.weekday() + 7 * WOCHEN_ZURUECK)
    gv = {**BerichtRouten._verlauf_antwort(db, tag, von, tag), "art": "woche"}
    return json.loads(json.dumps({"gz": gz, "wo": bericht.woche(db, kj, kw, jetzt=jetzt), "gv": gv, "st": stempel.status(db, jetzt)}, default=str))


def kachel(a: dict, jetzt: datetime, takt: int = 0, danach: str = "") -> dict:
    """Zeichnet die Kachel „Gleitzeit“ mit den Antworten a in der Übersicht (Node), zur festen Uhrzeit jetzt, und lässt dann takt Sekunden
    den Sekundentakt der App laufen. Rückgabe: kachelLesen() vor (vorher) und nach dem Takt, dazu was danach ergänzt."""
    st = a["st"] if a["st"].get("laeuft") else {"laeuft": False, "heute": a["st"].get("heute", {"ho": "", "dst": ""})}
    aufruf = f"""{DOM_ERGAENZUNG}{KACHEL_LESEN}
      const A = {json.dumps(a)};
      BODY.kinder = [];
      baue(`<div id="huelle"><div id="stempel-banner"></div><main id="inhalt"><div class="dash"><div class="kachelreihe kachelreihe-kennzahlen">${{{AUFRUF_KACHEL}}}</div></div></main></div>`, BODY);
      stempelAnzeige();
      const r = {{vorher: kachelLesen()}};
      if ({int(takt)}) takt({int(takt)});
      r.nachher = kachelLesen();
      {danach}
      return r;"""
    return oberflaeche(aufruf, jetzt.isoformat(timespec="seconds"), "#/start", st, {"GET /stempel": st})


def zeitpunkt(tag: date, uhrzeit: str) -> datetime:
    """Datum und hh:mm als datetime."""
    return datetime.combine(tag, time.fromisoformat(uhrzeit))


class Fall:
    """Ein Fall: Wegwerf-Datenbank vorbereiten, Uhr starten, Kachel bei laufender Uhr (A) und nach „Gehen“ ohne Uhr (B) lesen."""

    def __init__(self, tag: date, beginn: str, jetzt: str, vorbereiten=None, art: str = "ho", takt: int = 60):
        """tag, beginn und jetzt (hh:mm): Uhr seit beginn, „Gehen“ um jetzt. takt: Sekunden zwischen Zeichnen und Lesen von A."""
        self.db = frisch()
        if vorbereiten:
            vorbereiten(self.db)
        self.jetzt = zeitpunkt(tag, jetzt)
        stempel.start(self.db, art, zeitpunkt(tag, beginn))
        self.vor = antworten(self.db, self.jetzt - timedelta(seconds=takt))
        self.a = kachel(self.vor, self.jetzt - timedelta(seconds=takt), takt)
        stempel.stop(self.db, self.jetzt)
        self.nach = antworten(self.db, self.jetzt)
        self.b = kachel(self.nach, self.jetzt)["vorher"]


def mo_ganzer_tag(db) -> None:
    """Mo 16.11.2026 HO 08:00: Beginn des Kontos."""
    db.tag_setzen(MO, GANZER_TAG, 0, "", "")


@MIT_NODE
class GrundlageDerPruefung(unittest.TestCase):
    """Die Prüfung selbst: Ohne Uhr zeigt die Kachel genau das Konto des Dienstes (heute schon so). Fällt dieser Test, ist die Attrappe kaputt,
    nicht der Bau; dann sagen die anderen roten Tests nichts."""

    def setUp(self):
        """Voreinstellungen vor und nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_ohne_uhr_zeigt_die_kachel_das_konto_des_dienstes(self):
        """Mi 18.11.2026 12:00 ohne Uhr: Konto −16:00 (Di und Mi je −08:00), Bild mit letztem Punkt, Satz für den Screenreader."""
        db = frisch()
        mo_ganzer_tag(db)
        a = antworten(db, zeitpunkt(MI, "12:00"))
        self.assertEqual(a["gz"]["konto_min"], -960)
        k = kachel(a, zeitpunkt(MI, "12:00"))["vorher"]
        self.assertIsNotNone(k, "Kachel „Gleitzeit“ (.k-gleitzeit) nicht gefunden")
        self.assertEqual(k["wert"], "−16:00")
        self.assertIsNotNone(k["cy"], "kein Punkt „heute“ im Bild")
        self.assertIn("Gleitzeit-Konto", k["sr"])


@MIT_NODE
class LaeuftMit(unittest.TestCase):
    """N1: Bei laufender Uhr zeigt die Kachel nach einer Minute Takt genau das, was der Dienst nach „Gehen“ in dieser Minute liefert:
    Saldo-Text, Farbe, letzter Punkt im Bild. Fälle, in denen „Gehen“ das Konto ändert."""

    def setUp(self):
        """Voreinstellungen vor und nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def gleich(self, f: Fall, erwartet: str = None):
        """A (laufende Uhr, nach dem Takt) gleicht B (nach „Gehen“): Wert, letzter Punkt im Bild; erwartet: Wert von Hand gerechnet."""
        a, b = f.a["nachher"], f.b
        if erwartet:
            self.assertEqual(b["wert"], erwartet, "Dienst liefert nach „Gehen“ etwas anderes als von Hand gerechnet")
        self.assertEqual(a["wert"], b["wert"], "Saldo-Text der Kachel läuft nicht mit der Uhr (Wert nach „Gehen“ ist ein anderer)")
        self.assertEqual((a["cy"], a["ende"]), (b["cy"], b["ende"]), "letzter Punkt im Bild läuft nicht mit der Uhr")

    def test_arbeitstag(self):
        """Mi 18.11.2026, Uhr seit 07:30, Gehen 12:00: −16:00 + 04:30 = −11:30."""
        self.gleich(Fall(MI, "07:30", "12:00", mo_ganzer_tag), "−11:30")

    def test_erste_zeichnung_zaehlt_schon_mit(self):
        """Gleich beim Zeichnen (ohne Takt) steht der laufende Wert, nicht erst nach dem nächsten Sekundentakt: −11:30."""
        f = Fall(MI, "07:30", "12:00", mo_ganzer_tag, takt=0)
        self.assertEqual(f.a["vorher"]["wert"], "−11:30")

    def test_minutenwechsel_vor_dem_ersten_takt(self):
        """Gezeichnet um 11:59, erster Aufruf von gzKachelLaufend erst um 12:00 (ohne Takt dazwischen): die Kachel zeigt sofort −11:30,
        nicht bis zur nächsten Minute den Stand vom Zeichnen."""
        f = Fall(MI, "07:30", "12:00", mo_ganzer_tag)
        st = f.vor["st"]
        aufruf = f"""{DOM_ERGAENZUNG}{KACHEL_LESEN}
          const A = {json.dumps(f.vor)};
          BODY.kinder = [];
          baue(`<div id="huelle"><div id="stempel-banner"></div><main id="inhalt"><div class="dash"><div class="kachelreihe kachelreihe-kennzahlen">${{{AUFRUF_KACHEL}}}</div></div></main></div>`, BODY);
          globalThis.__plus = (globalThis.__plus || 0) + 60000;
          gzKachelLaufend();
          return kachelLesen();"""
        k = oberflaeche(aufruf, (f.jetzt - timedelta(seconds=60)).isoformat(timespec="seconds"), "#/start", st, {"GET /stempel": st})
        self.assertEqual(k["wert"], f.b["wert"])
        self.assertEqual((k["cy"], k["ende"]), (f.b["cy"], f.b["ende"]))

    def test_minutengenau_ohne_runden(self):
        """Uhr seit 07:30:00, Gehen 07:47 (17 Minuten): −16:00 + 00:17 = −15:43, keine Rundung auf 5 oder 15 Minuten."""
        self.gleich(Fall(MI, "07:30", "07:47", mo_ganzer_tag), "−15:43")

    def test_pflichtpause_wie_beim_gehen(self):
        """Uhr seit 11:50, Gehen 18:15 = 06:25; Pausenregel 6:00/0:30 anteilig zieht 25 Minuten ab: −16:00 + 06:00 = −10:00 (nicht −09:35)."""
        self.gleich(Fall(MI, "11:50", "18:15", mo_ganzer_tag), "−10:00")

    def test_kappzeit_nach_der_regelarbeitszeit(self):
        """Mi 02.12.2026 (ab regeln.KAPPZEIT_AB), Konto seit Mo 30.11.: Uhr seit 19:00, Gehen 20:30; nach 20:00 ist Kappzeit.
        −16:00 (Di, Mi) + 01:00 (19:00 bis 20:00) = −15:00, nicht −14:30."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            db.tag_setzen(date(2026, 11, 30), GANZER_TAG, 0, "", "")
        self.gleich(Fall(date(2026, 12, 2), "19:00", "20:30", vorbereiten), "−15:00")

    def test_saldo_dreht_ins_plus_mit_farbe(self):
        """Mo 16.11. HO 18:00 mit Freigabe (+10:00), Di −08:00, Mi Konto vor dem Gehen −06:00; Uhr 07:00 bis 16:30 dreht es über 0: Text mit „+“, Klasse plus."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            db.tag_setzen(MO, GANZER_TAG + 600, 0, "", "", freigabe=1)
        f = Fall(MI, "07:00", "16:30", vorbereiten)
        self.gleich(f)
        self.assertTrue(f.b["wert"].startswith("+"), f.b["wert"])
        self.assertIn("plus", f.a["nachher"]["klasse"])

    def test_weiter_nach_pause(self):
        """Mi 07:00 bis 11:00, „Pause“, „Weiter“ 11:30, Gehen 16:00: 04:00 + 04:30, die Lücke 00:30 deckt die Pflichtpause: −16:00 + 08:30 = −07:30."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            mo_ganzer_tag(db)
            stempel.start(db, "ho", zeitpunkt(MI, "07:00"))
            stempel.stop(db, zeitpunkt(MI, "11:00"), als_pause=True)
        self.gleich(Fall(MI, "11:30", "16:00", vorbereiten), "−07:30")

    def test_buero(self):
        """Uhr im Büro: zählt fürs Konto wie Homeoffice (−11:30)."""
        self.gleich(Fall(MI, "07:30", "12:00", mo_ganzer_tag, art="dst"), "−11:30")

    def test_jahreswechsel_verlauf_ueber_zwei_jahre(self):
        """Mo 04.01.2027, Konto seit Mo 28.12.2026: Verlauf der Kachel reicht ins Vorjahr (21.12.2026 bis heute); Uhr seit 08:00, Gehen 10:00."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            db.tag_setzen(date(2026, 12, 28), GANZER_TAG, 0, "", "")
        self.gleich(Fall(date(2027, 1, 4), "08:00", "10:00", vorbereiten))

    def test_schaltjahr_29_februar(self):
        """Di 29.02.2028 (Faschingsdienstag, Soll laut Regel): Konto seit Mo 28.02.; Uhr seit 08:00, Gehen 10:00."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            db.tag_setzen(date(2028, 2, 28), GANZER_TAG, 0, "", "")
        self.gleich(Fall(date(2028, 2, 29), "08:00", "10:00", vorbereiten))

    def test_teilzeit_abschnitt(self):
        """Teilzeit 20 h ab 01.11.2026 (04:00 je Tag): Mo 05:00 gebucht, Mi Uhr seit 08:00, Gehen 10:00."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            db.tag_setzen(MO, 300, 0, "", "")
            db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        self.gleich(Fall(MI, "08:00", "10:00", vorbereiten))

    def test_elternzeit_abschnitt(self):
        """Elternzeit (0 h) ab Di 17.11.2026: Arbeit am Mi zählt voll ins Konto; Uhr seit 08:00, Gehen 10:00."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            mo_ganzer_tag(db)
            db.abschnitt_speichern(Abschnitt(date(2026, 11, 17), date(2026, 12, 31), 0.0, "elternzeit", ""))
        self.gleich(Fall(MI, "08:00", "10:00", vorbereiten))

    def test_stundenweise_dienstbefreiung(self):
        """Mi mit 02:00 Dienstbefreiung: Uhr seit 10:00, Gehen 11:00; die Befreiung bleibt unter dem Tagessoll, Arbeit zählt voll."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            mo_ganzer_tag(db)
            db.tag_setzen(MI, 0, 0, "", "", befreit=120)
        self.gleich(Fall(MI, "10:00", "11:00", vorbereiten))


@MIT_NODE
class LaeuftNicht(unittest.TestCase):
    """N1, Gegenrichtung: Wo „Gehen“ das Gleitzeit-Konto nicht ändert, darf die Kachel nicht mitlaufen (sonst springt sie nach dem Gehen zurück).
    Heute grün, weil nichts mitläuft; nach dem Bau rot, wenn die Kachel nur „Konto + laufende Minuten“ rechnet."""

    def setUp(self):
        """Voreinstellungen vor und nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def unveraendert(self, f: Fall):
        """Dienst: Konto vor und nach dem Gehen gleich; Kachel bei laufender Uhr zeigt genau diesen Wert und Punkt."""
        self.assertEqual(f.vor["gz"]["konto_min"], f.nach["gz"]["konto_min"], "Fall falsch gewählt: „Gehen“ ändert das Konto")
        a = f.a["nachher"]
        self.assertEqual(a["wert"], f.b["wert"])
        self.assertEqual((a["cy"], a["ende"]), (f.b["cy"], f.b["ende"]))

    def test_krank_im_dienst_fuellt_auf(self):
        """Mi „Krank im Dienst“ mit HO 01:00 (aufgefüllt bis 08:00): weitere 01:00 ersetzen nur Auffüllung, das Konto bleibt −08:00 (Di)."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            mo_ganzer_tag(db)
            db.tag_setzen(MI, 60, 0, "krank_dienst", "")
        self.unveraendert(Fall(MI, "10:00", "11:00", vorbereiten))

    def test_samstag_geht_ins_freizeitkonto(self):
        """Sa 21.11.2026: Arbeit am Wochenende geht ins Freizeitkonto, nicht ins Gleitzeit-Konto."""
        self.unveraendert(Fall(date(2026, 11, 21), "10:00", "11:00", mo_ganzer_tag))

    def test_feiertag_neujahr(self):
        """Fr 01.01.2027 (Neujahr), Konto seit Mo 28.12.2026: Arbeit am Feiertag ändert das Gleitzeit-Konto nicht."""
        def vorbereiten(db):
            """Legt die Tage vor dem Fall an."""
            db.tag_setzen(date(2026, 12, 28), GANZER_TAG, 0, "", "")
        self.unveraendert(Fall(date(2027, 1, 1), "08:00", "10:00", vorbereiten))

    def test_null_minuten(self):
        """Kommen und Gehen in derselben Minute (12:00): nichts gebucht, Kachel unverändert −16:00."""
        f = Fall(MI, "12:00", "12:00", mo_ganzer_tag, takt=0)
        self.unveraendert(f)
        self.assertEqual(f.a["vorher"]["wert"], "−16:00")

    def test_uhr_seit_gestern_zaehlt_nicht_heute(self):
        """Uhr seit Di 17.11. 22:00, jetzt Mi 00:30 (Mitternacht): die Zeit gehört zu Dienstag; wie „Heute“ und „Diese Woche“ zählt die Kachel
        sie nicht mit und zeigt das Konto des Dienstes ohne Uhr."""
        db = frisch()
        mo_ganzer_tag(db)
        jetzt = zeitpunkt(MI, "00:30")
        stempel.start(db, "ho", zeitpunkt(date(2026, 11, 17), "22:00"))
        mit = antworten(db, jetzt - timedelta(seconds=60))
        a = kachel(mit, jetzt - timedelta(seconds=60), 60)["nachher"]
        ohne = kachel({**antworten(db, jetzt), "st": {"laeuft": False, "heute": {"ho": "", "dst": ""}}}, jetzt)["vorher"]
        self.assertEqual(a["wert"], ohne["wert"])
        self.assertEqual((a["cy"], a["ende"]), (ohne["cy"], ohne["ende"]))


@MIT_NODE
class RuheFuerScreenreader(unittest.TestCase):
    """Mitlaufen ohne Lärm: kein aria-live, das jede Sekunde meldet; der Satz gzSatz bleibt."""

    def test_takt_in_derselben_minute_meldet_nichts(self):
        """Ein Takt von 1 Sekunde in derselben Minute ändert keinen Text in einer aria-live-Fläche der Kachel und keine Kachel-Zahl."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        db = frisch()
        mo_ganzer_tag(db)
        stempel.start(db, "ho", zeitpunkt(MI, "07:30"))
        j = zeitpunkt(MI, "11:59") + timedelta(seconds=10)
        r = kachel(antworten(db, j), j, 1, danach="""
          const live = e => { for (let p = e; p instanceof El; p = p.parentElement) if (p.attrs["aria-live"] && p.attrs["aria-live"] !== "off") return true; return false; };
          r.geaendert = LOG.geaendert.filter(([e, a, b]) => live(e) && a !== b && e.closest(".k-gleitzeit")).map(([e, a, b]) => [a, b]);""")
        self.assertEqual(r["geaendert"], [])
        self.assertEqual(r["vorher"]["wert"], r["nachher"]["wert"])
        self.assertIn("Gleitzeit-Konto", r["nachher"]["sr"])


# ---- N10 Skala ----------------------------------------------------------------------------------------------------------------

def _css() -> str:
    """CSS der Kachel: start.css, Verlauf, Grundlage und alle Stile (themen/*.css)."""
    themen = os.path.join(HIER, "..", "app", "web", "themen")
    stile = sorted(os.listdir(themen)) if os.path.isdir(themen) else []     # Ordner themen gibt es nicht in jedem Stand
    web = os.path.join(HIER, "..", "app", "web")
    namen = [n for n in CSS_DATEIEN if os.path.isfile(os.path.join(web, n))] + [f"themen/{n}" for n in stile if n.endswith(".css")]
    return "\n".join(lesen(n) for n in namen)


def versteckt(teil: str) -> bool:
    """Blendet eine Regel mit „.mv“ im Selektor Texte der Art teil („stunde“ oder „kw“) aus (display:none oder visibility:hidden)?"""
    css = re.sub(r"/\*.*?\*/", "", _css(), flags=re.S)
    for sel, leib in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if ".mv" in sel and re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", leib):
            texte = teil != "grenze" and re.search(r"(?<![\w-])text(?![\w-])", sel)     # Grenzen sind Linien, „text“ trifft sie nicht
            if texte or re.search(rf"\.{teil}(?![\w-])", sel):
                return True
    return False


# Verlauf der Kachel: Mo 02.11. bis Mi 18.11.2026 (KW 45 bis KW 47), Konto zwischen −05:00 und +07:00, Grenzen ±10:00 im Bild
VERLAUF = {"von": "2026-11-02", "bis": "2026-11-18", "art": "woche", "plus_min": 600, "minus_min": 600, "kappungen": [],
           "punkte": [{"datum": f"2026-11-{t:02d}", "saldo_min": m} for t, m in
                      [(2, 0), (3, -120), (4, -300), (5, -180), (6, 60), (9, 120), (10, 240), (11, 420), (12, 300), (13, 180), (16, 90), (17, -60), (18, 30)]]}
KONTO = {"konto": "+00:30", "konto_min": 30, "start": "+00:00", "start_min": 0, "freizeit": "+00:00", "freizeit_min": 0, "freizeit_start": "+00:00",
         "freizeit_start_min": 0, "kappung": None}


def skala(gv: dict = VERLAUF) -> dict:
    """Kachel ohne Uhr am Mi 18.11.2026 12:00: Texte im Bild (Klasse, Inhalt, x, y, Anker), viewBox, Grenzlinien, Text außerhalb des Bilds
    (ohne Satz für den Screenreader) und die Stufen der Stundenachse, wie der Baustein sie für diese Werte wählt."""
    a = {"gz": KONTO, "gv": gv, "wo": {"tage": []}, "st": {"laeuft": False, "heute": {"ho": "", "dst": ""}}}
    return kachel(a, zeitpunkt(MI, "12:00"), danach="""
      const k = BODY.querySelector(".k-gleitzeit"), svg = k && k.querySelector("svg");
      const klasse = e => { for (let p = e; p && p !== svg; p = p.parentElement) if (p.className) return p.className; return ""; };
      r.texte = svg ? svg.querySelectorAll("text").map(t => ({klasse: klasse(t), text: text(t), x: +t.attrs.x, y: +t.attrs.y, anker: t.attrs["text-anchor"] || "start"})) : [];
      r.viewbox = svg ? String(svg.attrs.viewBox).split(/\\s+/).map(Number) : [];
      r.grenzen = svg ? svg.querySelectorAll("line.grenze").map(l => +l.attrs.y1) : [];
      const sichtbar = e => e === svg || (e.className || "").split(/\\s+/).includes("sr") || e.attrs["aria-hidden"] === "true" ? "" :
        e.kinder.map(c => typeof c === "string" ? c : sichtbar(c)).join(" ");
      r.aussen = k ? sichtbar(k) : "";
      const w = A.gv.punkte.map(p => p.saldo_min), ach = gzAchse(w, A.gv.plus_min, -A.gv.minus_min), st = gzStufen(ach.unten, ach.oben);
      r.stufen = [gzStunden(st.werte.at(-1)), gzStunden(0), gzStunden(st.werte[0])];""")


@MIT_NODE
class Skala(unittest.TestCase):
    """N10: Stundenwerte links (oberste Stufe, Nulllinie, unterste Stufe) und Zeitraum unten (erste/letzte KW oder Datum) sind sichtbar: entweder
    als Text im Bild, der innerhalb der viewBox liegt und nicht per CSS ausgeblendet ist, oder als Text der Kachel außerhalb des Bilds."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Kachel einmal."""
        cls.r = skala()

    def sichtbare(self, art: str) -> set:
        """Sichtbare Achsentexte der Art art („stunde“ oder „kw“): im Bild innerhalb der viewBox (Breite geschätzt) und nicht ausgeblendet."""
        vx, vy, vb, vh = self.r["viewbox"] or [0, 0, 0, 0]
        texte = set()
        if versteckt(art):
            return texte
        for t in self.r["texte"]:
            if art not in t["klasse"].split() and not (art == "stunde" and t["klasse"] == "stunde"):
                continue
            w = len(t["text"]) * SCHRIFT * ZEICHEN_EM
            links = t["x"] - (w if t["anker"] == "end" else w / 2 if t["anker"] == "middle" else 0)
            if links >= vx - 1 and links + w <= vx + vb + 1 and vy <= t["y"] <= vy + vh:
                texte.add(t["text"])
        return texte

    def test_grundlage_stufen_bekannt(self):
        """Der Baustein wählt für −05:00 bis +07:00 mit Grenzen ±10:00 eine oberste Stufe über 0 und eine unterste unter 0 (heute grün)."""
        oben, null, unten = self.r["stufen"]
        self.assertEqual(null, "0 h")
        self.assertNotEqual(oben, null)
        self.assertNotEqual(unten, null)

    def test_stundenwerte_oben_null_unten_sichtbar(self):
        """Oberste Stufe, „0 h“ und unterste Stufe stehen sichtbar an der Kachel."""
        sichtbar = self.sichtbare("stunde") | set(re.findall(r"[−-]?\d+\s*h\b", self.r["aussen"]))
        for s in self.r["stufen"]:
            self.assertIn(s, {x.replace("-", "−").replace(" ", " ") for x in sichtbar}, f"Stundenwert {s} nicht sichtbar (Texte im Bild: {self.r['texte']})")

    def test_zeitraum_unten_erste_und_letzte_woche(self):
        """Zeitraum 02.11. bis 18.11.2026: „KW 45“ und „KW 47“ oder „02.11.“ und „18.11.“ stehen sichtbar an der Kachel."""
        sichtbar = " ".join(self.sichtbare("kw")) + " " + self.r["aussen"]
        kw = "KW 45" in sichtbar and "KW 47" in sichtbar
        datum = bool(re.search(r"0?2\.11\.", sichtbar)) and "18.11." in sichtbar
        self.assertTrue(kw or datum, f"Zeitraum nicht sichtbar: {sichtbar!r}")

    def test_grenzen_bleiben_im_bild(self):
        """Plus- und Minus-Grenze (±10:00) als Linie innerhalb der viewBox, nicht ausgeblendet."""
        vx, vy, vb, vh = self.r["viewbox"]
        self.assertEqual(len(self.r["grenzen"]), 2, self.r["grenzen"])
        for y in self.r["grenzen"]:
            self.assertTrue(vy <= y <= vy + vh, (y, self.r["viewbox"]))
        self.assertFalse(versteckt("grenze"))

    def test_screenreader_satz_bleibt(self):
        """Satz gzSatz in .sr: „Gleitzeit-Konto vom 02.11.2026 bis 18.11.2026: Stand +00:30 …“."""
        k = kachel({"gz": KONTO, "gv": VERLAUF, "wo": {"tage": []}, "st": {"laeuft": False}}, zeitpunkt(MI, "12:00"))["vorher"]
        self.assertIn("Gleitzeit-Konto vom 02.11.2026 bis 18.11.2026: Stand +00:30", k["sr"])

    def test_achsentexte_im_bild_ueberlappen_nicht(self):
        """Sichtbare Stundentexte im Bild liegen mindestens eine Schriftzeile auseinander (12 Einheiten), sonst stoßen sie bei großer Schrift."""
        ys = sorted(t["y"] for t in self.r["texte"] if t["klasse"] == "stunde" and t["text"] in self.sichtbare("stunde"))
        for a, b in zip(ys, ys[1:]):
            self.assertGreaterEqual(b - a, SCHRIFT, ys)


class SkalaCss(unittest.TestCase):
    """N10 im Quelltext: Die Kachel blendet die Achsentexte nicht mehr pauschal aus; Werte der Skala kommen über CSS-Variablen (Design wechselbar)."""

    def test_kein_pauschales_ausblenden_der_texte(self):
        """Die Regel `.dash .kachel>.mv :is(text,…){display:none}` (Sichtung 10.12.2026) blendet nicht mehr Stunden und Zeitraum aus."""
        self.assertFalse(versteckt("stunde"), "Stundentexte der Kachel per CSS ausgeblendet")
        self.assertFalse(versteckt("kw"), "Zeitraumtexte der Kachel per CSS ausgeblendet")

    def test_kommentar_ohne_skala_ist_weg(self):
        """Der Kommentar „Die Kachel blendet die Achsentexte aus“ in gleitzeit_verlauf.js beschreibt nicht mehr den Stand."""
        self.assertNotIn("Die Kachel blendet die Achsentexte aus", lesen("bausteine/gleitzeit_verlauf.js"))


@MIT_NODE
class SkalaSicher(unittest.TestCase):
    """Daten der Antwort gehen nur maskiert in Bild und Skala (kein innerHTML mit ungeprüften Daten)."""

    def test_markup_im_datum_wird_nicht_ausgefuehrt(self):
        """Zeitraum und Datum mit Markup: kein <img> und kein onerror in der Kachel."""
        boese = '2026-11-02"><img src=x onerror=alert(1)>'
        gv = {**VERLAUF, "von": boese, "punkte": [{"datum": boese, "saldo_min": 0}, *VERLAUF["punkte"][1:]]}
        # Am Elementbaum prüfen: die Attrappe gibt Attribute in outerHTML unmaskiert zurück, der Rohtext sagt darum nichts.
        r = kachel({"gz": KONTO, "gv": gv, "wo": {"tage": []}, "st": {"laeuft": False}}, zeitpunkt(MI, "12:00"), danach="""
          const els = BODY.querySelector(".k-gleitzeit").alle();
          r.img = els.filter(e => e.tag === "img").length;
          r.on = els.flatMap(e => Object.keys(e.attrs).filter(a => /^on/i.test(a)));""")
        self.assertEqual(r["img"], 0, "Markup aus den Daten wurde zum Element")
        self.assertEqual(r["on"], [])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class DesignZustaende(unittest.TestCase):
    """Zuerst die Zustände: „start/gleitzeit-laeuft“ (Uhr läuft) und „start/gleitzeit-skala“ gehören zur Seite start und stehen in der Phasenliste."""

    def test_zustaende_gehoeren_zur_seite_start(self):
        """pruef_design.mjs --liste ordnet beide Zustände der Seite start zu."""
        aus = subprocess.run([shutil.which("node"), os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs"), "--liste"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        z = json.loads(aus.stdout)["zustaende"]
        self.assertEqual(z.get(ZUSTAND_LAEUFT), "start")
        self.assertEqual(z.get(ZUSTAND_SKALA), "start")

    def test_phasenliste_nennt_beide(self):
        """PHASEN_VOR_DER_TEILUNG (test_pruef_design) enthält beide Zustände."""
        from tests.test_pruef_design import PHASEN_VOR_DER_TEILUNG
        namen = [n for phase in PHASEN_VOR_DER_TEILUNG.values() for n in phase.split()] if isinstance(next(iter(PHASEN_VOR_DER_TEILUNG.values())), str) \
            else [n for phase in PHASEN_VOR_DER_TEILUNG.values() for n in phase]
        for zustand in ZUSTAENDE_NAMEN:
            self.assertIn(zustand, namen)


if __name__ == "__main__":
    unittest.main()
