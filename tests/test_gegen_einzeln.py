# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Wunsch vom 23.11.2026, 19:10 (Seite Zeit -> Tag), unabhängig vom Bau geschrieben.

Ausgang: Ein Tag mit zwei Einträgen (HO 06:03–12:13 und HO 17:36–18:37) steht als eine Zeile „HO 07:11 · 06:03–18:37 · Pause 05:23“;
die Lücke zwischen den Einträgen erscheint fälschlich als Pause.
Neu: Hat ein Tag mehr als einen Eintrag (Kommen–Gehen), zeigt die Seite Tag unter der Tageszeile jeden Eintrag einzeln (Ort HO/Büro, von–bis,
Dauer; Pause nur, wenn der Eintrag selbst eine Pause hat). Die Tageszeile nennt statt „Pause 05:23“ „2 Einträge“, Ist und Saldo bleiben.
Ein Eintrag: alles wie heute. Die Zeile „läuft“ der Stempeluhr bleibt darunter. Woche und Monat behalten die kompakte Zeile, geben die Lücke
aber nicht als Pause aus. Tippen auf einen Einzeleintrag öffnet das Bearbeiten des Tages. Rechenkern unverändert.

Die Daten entstehen echt: Stempeluhr (stempel.start/stop) in einer frischen Datenbank, danach bericht.woche bzw. bericht.monat wie hinter
GET /api/woche und GET /api/monat. Diese Antwort zeichnet die Oberfläche in Node (Ersatz-DOM und Ablauf aus test_gegen_taglive). Geprüft wird
nur der sichtbare Text, nicht die Form der neuen Felder: welchen Namen der Bau für die Einzeleinträge wählt, ist ihm überlassen.

Handrechnung (Mo 23.11.2026, Regeln ab Werk: 40 Std./5 Tage = Soll 08:00, Pausenregel über 6:00 bis 0:30 anteilig):
  06:03–12:13 = 06:10 (370 Minuten; der Fall aus dem Bild hat keine Pause, darum Gehen mit Pause 0 statt Regel, die 10 Minuten abzöge)
  17:36–18:37 = 01:01 (61 Minuten, unter der Schwelle, keine Pause)
  Summe 07:11 (431), Soll 08:00, Saldo −00:49. Zusammengefasst: 06:03–18:37 = 12:34, minus 07:11 = „Pause 05:23“ (die Lücke).
Mit echter Pause: 06:00–13:00 = 7:00, Regel 0:30 -> 06:30; 17:00–18:00 = 01:00; Summe 07:30; Lücke als Pause wäre 18:00−06:00−07:30 = 04:30.
Gemischt: HO 06:03–12:13 (06:10, Pause 0) und Büro 13:00–15:00 (02:00); Summe 08:10, Saldo +00:10.
Über Mitternacht (Fr 20.11.): 08:00–12:00 = 04:00 und 22:30–00:40 = 02:10 (gebucht auf den Tag des Beginns); Summe 06:10, Saldo −01:50.
Mit laufender Uhr (heute 19:00): zwei Einträge wie oben, Uhr HO seit 18:50 = 00:10 -> Karte Ist 07:21, Saldo −00:39."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from datetime import datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from tests.test_gegen_taglive import oberflaeche, uhr, KEINE_UHR  # noqa: E402  (nur Hilfsfunktionen, keine Testklassen)
from daten import konfig, stempel  # noqa: E402
from kern import bericht  # noqa: E402

# ---- Namen und Muster: an den Bau anpassen ------------------------------------------------------------------------------------
ZUSTAND = "tag/mehrere-eintraege"                  # Design-Zustand der Seite Tag mit zwei Einträgen
LISTE = "tag-mehrere-eintraege"                    # derselbe Zustand, wie pruef_design.mjs --liste ihn nennt
ANZAHL_TEXT = "{} Einträge"                        # Tageszeile bei mehreren Einträgen statt „Pause …“
BIS = "–"                                          # Zeichen zwischen von und bis (wie uhrText)
HO_TEXT = re.compile(r"\b(HO|Homeoffice)\b")       # Ort Homeoffice in einer Eintragszeile
BUERO_TEXT = re.compile(r"\bBüro\b")               # Ort Büro in einer Eintragszeile
BEARBEITEN_AKTION = "tagBearbeiten"                # Aktion „Tag bearbeiten“ (data-klick), alternativ eine Zeile in ZEIT_TAGE mit data-d
HILFE_MUSTER = re.compile(r"Eintr[^`]*einzeln|einzeln[^`]*Eintr")   # Hilfe-Satz zum Tag: mehrere Einträge stehen einzeln da
ROUTE = lambda db, antwort: stempel.mit_eintraegen(db, antwort, "hhmm")  # noqa: E731  was die Routen /api/woche und /api/monat an bericht.* anhängen
# ---------------------------------------------------------------------------------------------------------------------------------

HEUTE = "2026-11-23"                               # Montag, KW 48
FREITAG = "2026-11-20"                             # KW 47
JETZT = datetime(2026, 11, 23, 19, 0)
FEST = "2026-11-23T19:00:00"
VERLAUF = {"jahr": 2026, "punkte": [], "plus_min": 0, "minus_min": 0}
MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def gestempelt(*bloecke, regeln: dict = None) -> object:
    """Frische Datenbank (Regeln ab Werk, dazu regeln) mit den Blöcken (art, beginn, ende, pause_min) der Stempeluhr; pause_min None = Pausenregel."""
    konfig.zuruecksetzen()
    if regeln:
        konfig.setzen(regeln)
    db = frisch()
    for art, beginn, ende, pause in bloecke:
        stempel.start(db, art, beginn)
        stempel.stop(db, ende, pause_min=pause)
    return db


def zwei_ho() -> object:
    """Der Fall aus dem Bild: HO 06:03–12:13 (Pause 0) und HO 17:36–18:37 am Mo 23.11.2026."""
    return gestempelt(("ho", datetime(2026, 11, 23, 6, 3), datetime(2026, 11, 23, 12, 13), 0),
                      ("ho", datetime(2026, 11, 23, 17, 36), datetime(2026, 11, 23, 18, 37), None))


def woche_von(db, kw: int = 48) -> dict:
    """Antwort wie GET /api/woche/2026/<kw> am 23.11.2026, 19:00 (JSON hin und zurück wie über das Netz)."""
    return json.loads(json.dumps(ROUTE(db, bericht.woche(db, 2026, kw, "hhmm", jetzt=JETZT))))


# Zeilen auf der Seite: kleinstes Element mit dem Text, dann hinauf bis zur nächsten Fläche, die etwas auslöst (data-d, data-klick, href, button).
ZEILEN = r"""
const ganz = e => text(e);
function kleinstes(t) { return BODY.alle().filter(x => x.closest("#inhalt") && text(x).includes(t) && !x.alle().some(k => text(k).includes(t)))[0] || null; }
function zeile(t) {
  const e = kleinstes(t); if (!e) return null;
  let z = null; for (let p = e; p instanceof El && p.id !== "inhalt"; p = p.parentElement) if (p.attrs["data-d"] || p.attrs["data-klick"] || p.attrs.href || p.tag === "button") { z = p; break; }
  if (!z) return {text: "", bearbeiten: false, d: "", id: -1};
  let imTag = false; for (let p = e; p instanceof El; p = p.parentElement) if (passt(p, ZEIT_TAGE)) imTag = true;
  const bearb = imTag || z.attrs["data-klick"] === "__BEARBEITEN__";
  return {text: text(z), bearbeiten: bearb, d: z.attrs["data-d"] || z.attrs["data-arg"] || "", id: BODY.alle().indexOf(z)};
}
const stelle = t => { const s = text(BODY.querySelector("#inhalt")); return s.indexOf(t); };
""".replace("__BEARBEITEN__", BEARBEITEN_AKTION)


def tag_seite(datum: str, woche: dict, kw: int = 48, uhr_: dict = None, suchen: tuple = ()) -> dict:
    """Zeichnet die Seite Tag für datum mit der echten Wochen-Antwort; liefert Seitentext, Karte und die Zeilen zu den Texten in suchen."""
    uhr_ = uhr_ or KEINE_UHR
    return oberflaeche(f"""{ZEILEN}
      const html = await seiteZeichnen(seiteTag);
      const h = [...BODY.querySelectorAll("#tag-karte")][0];
      const such = {json.dumps(list(suchen))};
      return {{html, seite: text(BODY.querySelector("#inhalt")), karte: text(h), zeilen: Object.fromEntries(such.map(t => [t, zeile(t)])),
               stellen: Object.fromEntries(such.map(t => [t, stelle(t)]))}};""",
                       FEST, f"#/tag/{datum}", uhr_, {f"GET /woche/2026/{kw}": woche, "GET /stempel": uhr_, "GET /gleitzeit/verlauf/2026": VERLAUF})


def zeit_seite(seite: str, hash_: str, antworten: dict) -> dict:
    """Zeichnet Woche oder Monat; liefert je Tag (data-d) die Texte aller Zeilen mit diesem Tag."""
    return oberflaeche(f"""
      globalThis.getComputedStyle = () => __leer(); globalThis.scrollY = 0; globalThis.innerHeight = 800;   // monatKlebt misst Höhen; im Ersatz-DOM gibt es keine
      await seiteZeichnen({seite});
      const z = {{}}; for (const e of BODY.querySelectorAll("#inhalt .tag[data-d]")) (z[e.attrs["data-d"]] ||= []).push(text(e));
      return {{zeilen: z, seite: text(BODY.querySelector("#inhalt"))}};""", FEST, hash_, KEINE_UHR, {**antworten, "GET /stempel": KEINE_UHR})


@MIT_NODE
class ZweiEintraege(unittest.TestCase):
    """Der Fall aus dem Bild: zwei HO-Einträge am selben Tag."""

    @classmethod
    def setUpClass(cls):
        """Einmal stempeln und zeichnen; die Fälle lesen nur."""
        cls.r = tag_seite(HEUTE, woche_von(zwei_ho()), suchen=(f"06:03{BIS}12:13", f"17:36{BIS}18:37", ANZAHL_TEXT.format(2)))
        konfig.zuruecksetzen()

    def test_keine_luecke_als_pause(self):
        """„Pause 05:23“ (Lücke 12:13 bis 17:36 plus nichts) steht nirgends auf der Seite."""
        self.assertNotIn("05:23", self.r["seite"])

    def test_tageszeile_nennt_zwei_eintraege(self):
        """Die Tageszeile sagt „2 Einträge“ und behält Ist 07:11 und Saldo −00:49."""
        z = self.r["zeilen"][ANZAHL_TEXT.format(2)]
        self.assertIsNotNone(z, "kein „2 Einträge“ auf der Seite: " + self.r["seite"])
        self.assertIn("07:11", z["text"])
        self.assertIn("−00:49", z["text"])

    def test_karte_summe_unveraendert(self):
        """Karte: Ist 07:11, Soll 08:00, Saldo −00:49 (keine neue Rechnung)."""
        for wert in ("07:11", "08:00", "−00:49"):
            self.assertIn(wert, self.r["karte"])

    def test_erster_eintrag_einzeln(self):
        """Zeile HO 06:03–12:13 mit Dauer 06:10, ohne Pause."""
        z = self.r["zeilen"][f"06:03{BIS}12:13"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertRegex(z["text"], HO_TEXT)
        self.assertIn("06:10", z["text"])
        self.assertNotIn("Pause", z["text"])

    def test_zweiter_eintrag_einzeln(self):
        """Zeile HO 17:36–18:37 mit Dauer 01:01, ohne Pause."""
        z = self.r["zeilen"][f"17:36{BIS}18:37"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertRegex(z["text"], HO_TEXT)
        self.assertIn("01:01", z["text"])
        self.assertNotIn("Pause", z["text"])

    def test_eintraege_sind_getrennte_zeilen_unter_der_tageszeile(self):
        """Jeder Eintrag in eigener Zeile, keine davon die Tageszeile; Reihenfolge Tageszeile, 06:03, 17:36."""
        z, s = self.r["zeilen"], self.r["stellen"]
        a, b, tag = z[f"06:03{BIS}12:13"], z[f"17:36{BIS}18:37"], z[ANZAHL_TEXT.format(2)]
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        self.assertIsNotNone(tag)
        self.assertEqual(len({a["id"], b["id"], tag["id"]}), 3, "Einträge und Tageszeile teilen sich eine Fläche")
        self.assertNotIn("17:36", a["text"])
        self.assertNotIn("06:03", b["text"])
        self.assertLess(s[ANZAHL_TEXT.format(2)], s[f"06:03{BIS}12:13"])
        self.assertLess(s[f"06:03{BIS}12:13"], s[f"17:36{BIS}18:37"])

    def test_tippen_auf_eintrag_oeffnet_nur_diesen_eintrag(self):
        """Seit 25.11.2026 (Wunsch): jede Zeile ist ein eigener Knopf für ihren Eintrag, nicht das Bearbeiten des ganzen Tages (kein Tag in ZEIT_TAGE)."""
        for t in (f"06:03{BIS}12:13", f"17:36{BIS}18:37"):
            z = self.r["zeilen"][t]
            self.assertIsNotNone(z, t)
            self.assertFalse(z["bearbeiten"], f"{t}: öffnet das Bearbeiten des ganzen Tages")
            self.assertEqual(z["d"], "", t)


@MIT_NODE
class EinEintrag(unittest.TestCase):
    """Genau ein Eintrag: alles wie heute (eine Zeile mit Kommen–Gehen · Pause, kein Zähler)."""

    def test_wie_bisher(self):
        """HO 06:03–12:13 mit Pause von Hand 0: keine Pflichtpause (Entscheidung des Entwicklers 02.12.2026): „06:03–12:13 · Pause 00:00“ einmal auf
        der Seite, kein „1 Eintrag“."""
        db = gestempelt(("ho", datetime(2026, 11, 23, 6, 3), datetime(2026, 11, 23, 12, 13), 0))
        r = tag_seite(HEUTE, woche_von(db))
        konfig.zuruecksetzen()
        self.assertIn(f"06:03{BIS}12:13 · Pause 00:00", r["seite"])
        self.assertEqual(r["seite"].count(f"06:03{BIS}12:13"), 1, r["seite"])
        self.assertNotRegex(r["seite"], r"\b1 Eintrag\b")
        self.assertIn("06:10", r["karte"])                     # Ist ohne Pflichtpause (vorher 06:00)


@MIT_NODE
class EchtePauseJeEintrag(unittest.TestCase):
    """06:00–13:00 und 17:00–18:00: die Lücke von 4 Stunden deckt die Pflichtpause (Pausenregel 25.11.2026), keiner hat eine Pause."""

    @classmethod
    def setUpClass(cls):
        """Stempeln (beide Male Pausenregel) und zeichnen."""
        db = gestempelt(("ho", datetime(2026, 11, 23, 6, 0), datetime(2026, 11, 23, 13, 0), None),
                        ("ho", datetime(2026, 11, 23, 17, 0), datetime(2026, 11, 23, 18, 0), None))
        cls.r = tag_seite(HEUTE, woche_von(db), suchen=(f"06:00{BIS}13:00", f"17:00{BIS}18:00", ANZAHL_TEXT.format(2)))
        konfig.zuruecksetzen()

    def test_luecke_deckt_die_pause_am_ersten_eintrag(self):
        """06:00–13:00: Dauer 07:00, keine Pause."""
        z = self.r["zeilen"][f"06:00{BIS}13:00"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertIn("07:00", z["text"])
        self.assertNotIn("Pause", z["text"])

    def test_keine_pause_am_zweiten(self):
        """17:00–18:00: Dauer 01:00, keine Pause."""
        z = self.r["zeilen"][f"17:00{BIS}18:00"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertIn("01:00", z["text"])
        self.assertNotIn("Pause", z["text"])

    def test_luecke_nicht_als_pause(self):
        """„Pause 04:00“ (die Lücke) steht nirgends; Tageszeile 08:00 mit „2 Einträge“."""
        self.assertNotIn("Pause 04:00", self.r["seite"])
        z = self.r["zeilen"][ANZAHL_TEXT.format(2)]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertIn("08:00", z["text"])


@MIT_NODE
class GemischtHoUndBuero(unittest.TestCase):
    """HO 06:03–12:13 und Büro 13:00–15:00: jede Zeile nennt ihren Ort."""

    @classmethod
    def setUpClass(cls):
        """Stempeln (HO mit Pause 0, Büro nach Regel) und zeichnen."""
        db = gestempelt(("ho", datetime(2026, 11, 23, 6, 3), datetime(2026, 11, 23, 12, 13), 0),
                        ("dst", datetime(2026, 11, 23, 13, 0), datetime(2026, 11, 23, 15, 0), None))
        cls.r = tag_seite(HEUTE, woche_von(db), suchen=(f"06:03{BIS}12:13", f"13:00{BIS}15:00", ANZAHL_TEXT.format(2)))
        konfig.zuruecksetzen()

    def test_ho_zeile(self):
        """06:03–12:13 nennt HO und nicht Büro, Dauer 06:10."""
        z = self.r["zeilen"][f"06:03{BIS}12:13"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertRegex(z["text"], HO_TEXT)
        self.assertNotRegex(z["text"], BUERO_TEXT)
        self.assertIn("06:10", z["text"])

    def test_buero_zeile(self):
        """13:00–15:00 nennt Büro und nicht HO, Dauer 02:00."""
        z = self.r["zeilen"][f"13:00{BIS}15:00"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertRegex(z["text"], BUERO_TEXT)
        self.assertNotRegex(z["text"], HO_TEXT)
        self.assertIn("02:00", z["text"])

    def test_tag_summe(self):
        """Tageszeile „2 Einträge“ mit Ist 08:10 und Saldo +00:10; keine Lücke 00:47 als Pause."""
        z = self.r["zeilen"][ANZAHL_TEXT.format(2)]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertIn("08:10", z["text"])
        self.assertNotIn("Pause 00:47", self.r["seite"])


@MIT_NODE
class UeberMitternacht(unittest.TestCase):
    """Fr 20.11.: 08:00–12:00 und 22:30–00:40 (Gehen am Sa); beides gehört zum Freitag."""

    @classmethod
    def setUpClass(cls):
        """Stempeln und den Freitag (KW 47) zeichnen."""
        db = gestempelt(("ho", datetime(2026, 11, 20, 8, 0), datetime(2026, 11, 20, 12, 0), None),
                        ("ho", datetime(2026, 11, 20, 22, 30), datetime(2026, 11, 21, 0, 40), None),
                        regeln={"stempel_mitternacht": True})   # über Mitternacht nur mit der Regel (ab Werk aus, Entscheidung des Entwicklers vom 24.11.2026)
        cls.r = tag_seite(FREITAG, woche_von(db, 47), kw=47, suchen=(f"08:00{BIS}12:00", f"22:30{BIS}", ANZAHL_TEXT.format(2)))
        konfig.zuruecksetzen()

    def test_zweiter_eintrag_ueber_mitternacht(self):
        """22:30 bis 00:40 (oder 24:40), Dauer 02:10, ohne Pause."""
        z = self.r["zeilen"][f"22:30{BIS}"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertRegex(z["text"], rf"22:30{BIS}(00|24):40")
        self.assertIn("02:10", z["text"])
        self.assertNotIn("Pause", z["text"])

    def test_erster_eintrag(self):
        """08:00–12:00, Dauer 04:00."""
        z = self.r["zeilen"][f"08:00{BIS}12:00"]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertIn("04:00", z["text"])

    def test_tageszeile(self):
        """„2 Einträge“, Ist 06:10, Saldo −01:50; keine Lücke (10:30) als Pause."""
        z = self.r["zeilen"][ANZAHL_TEXT.format(2)]
        self.assertIsNotNone(z, self.r["seite"])
        self.assertIn("06:10", z["text"])
        self.assertIn("−01:50", z["text"])
        self.assertNotIn("10:30", self.r["seite"])


@MIT_NODE
class MitLaufenderUhr(unittest.TestCase):
    """Zwei Einträge und die Uhr läuft seit 18:50: Einträge einzeln, darunter die Zeile „läuft“."""

    @classmethod
    def setUpClass(cls):
        """Zwei Einträge stempeln, Uhr läuft (Stand wie GET /stempel), zeichnen."""
        cls.r = tag_seite(HEUTE, woche_von(zwei_ho()), uhr_=uhr(HEUTE, "18:50", 10 * 60, heute_ho="07:11"),
                          suchen=(f"06:03{BIS}12:13", f"17:36{BIS}18:37", "seit 18:50", ANZAHL_TEXT.format(2)))
        konfig.zuruecksetzen()

    def test_einzeln_und_laeuft_darunter(self):
        """Beide Einträge vor der Zeile „seit 18:50 · läuft“."""
        s = self.r["stellen"]
        for t in (f"06:03{BIS}12:13", f"17:36{BIS}18:37", "seit 18:50"):
            self.assertGreaterEqual(s[t], 0, f"{t} fehlt: " + self.r["seite"])
        self.assertLess(s[f"17:36{BIS}18:37"], s["seit 18:50"])
        self.assertIn("läuft", self.r["zeilen"]["seit 18:50"]["text"])

    def test_karte_mit_laufender_zeit(self):
        """Karte: 07:11 + 00:10 = 07:21, Saldo −00:39; keine Lücke als Pause."""
        self.assertIn("07:21", self.r["karte"])
        self.assertIn("−00:39", self.r["karte"])
        self.assertNotIn("05:23", self.r["seite"])

    def test_laufende_zeile_ist_kein_eintrag(self):
        """Die Uhr zählt nicht als dritter Eintrag (kein „3 Einträge“)."""
        self.assertNotIn(ANZAHL_TEXT.format(3), self.r["seite"])
        self.assertIn(ANZAHL_TEXT.format(2), self.r["seite"])


@MIT_NODE
class WocheUndMonatKompakt(unittest.TestCase):
    """Woche und Monat: eine kompakte Zeile je Tag, aber nicht „Pause 05:23“ aus der Lücke."""

    @classmethod
    def setUpClass(cls):
        """Zwei Einträge stempeln, Woche 48 und Monat 11/2026 wie vom Dienst holen und zeichnen."""
        db = zwei_ho()
        cls.woche = zeit_seite("seiteWoche", "#/woche/2026-11-23", {"GET /woche/2026/48": woche_von(db), "GET /gleitzeit/verlauf/2026": VERLAUF})
        cls.monat = zeit_seite("seiteMonat", "#/monat/2026-11-23", {"GET /monat/2026/11": json.loads(json.dumps(ROUTE(db, bericht.monat(db, 2026, 11, "hhmm"))))})
        konfig.zuruecksetzen()

    def pruefen(self, r: dict):
        """Genau eine Zeile für den 23.11., mit 07:11, ohne Lücke als Pause und ohne Einzeleinträge."""
        z = r["zeilen"].get(HEUTE, [])
        self.assertEqual(len(z), 1, r["zeilen"])
        self.assertIn("07:11", z[0])
        self.assertNotIn("Pause 05:23", z[0])
        self.assertNotIn(f"17:36{BIS}18:37", z[0])

    def test_woche(self):
        """Woche KW 48."""
        self.pruefen(self.woche)

    def test_monat(self):
        """Monat November 2026 (Liste)."""
        self.pruefen(self.monat)


class DienstLiefertEinzeleintraege(unittest.TestCase):
    """GET /woche (bericht.woche) gibt die Einzeleinträge mit, ohne die Summen zu ändern (Form der Felder frei)."""

    def setUp(self):
        """Regeln ab Werk, danach wieder ab Werk."""
        self.addCleanup(konfig.zuruecksetzen)

    def test_beide_bloecke_im_tag(self):
        """Der Tag kennt 12:13 und 17:36 (Grenzen zwischen den Einträgen), Ist 431, Saldo −49."""
        t = next(z for z in woche_von(zwei_ho())["tage"] if z["datum"] == HEUTE)
        roh = json.dumps(t, ensure_ascii=False)
        self.assertIn("12:13", roh)
        self.assertIn("17:36", roh)
        self.assertEqual(t["ist_min"], 431)
        self.assertEqual(t["saldo_min"], -49)

    def test_ein_eintrag_summe(self):
        """Ein Block 06:03–12:13 mit Pause von Hand 0: keine Pflichtpause (Entscheidung des Entwicklers 02.12.2026, vorher 360), Kommen/Gehen wie bisher."""
        t = next(z for z in woche_von(gestempelt(("ho", datetime(2026, 11, 23, 6, 3), datetime(2026, 11, 23, 12, 13), 0)))["tage"]
                 if z["datum"] == HEUTE)
        self.assertEqual((t["ist_min"], t["kommen"], t["gehen"], t["pause"]), (370, "06:03", "12:13", "00:00"))


class DesignUndHilfe(unittest.TestCase):
    """Design-Zustand tag/mehrere-eintraege und Hilfe-Satz zum Tag."""

    @MIT_NODE
    def test_zustand_gehoert_zur_seite_tag(self):
        """pruef_design.mjs --liste ordnet den Zustand der Seite tag zu."""
        aus = subprocess.run([shutil.which("node"), os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs"), "--liste"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        self.assertEqual(json.loads(aus.stdout)["zustaende"].get(LISTE), "tag")

    def test_phasenliste_nennt_den_zustand(self):
        """PHASEN_VOR_DER_TEILUNG (test_pruef_design) enthält den Zustand."""
        from tests.test_pruef_design import PHASEN_VOR_DER_TEILUNG
        namen = [n for phase in PHASEN_VOR_DER_TEILUNG.values() for n in phase]
        self.assertIn(ZUSTAND, namen)

    def test_hilfe_nennt_einzelne_eintraege(self):
        """Ein Hilfe-Text sagt, dass mehrere Einträge eines Tages einzeln stehen."""
        self.assertTrue(any(HILFE_MUSTER.search(z) for z in lesen("seiten/hilfe.js").splitlines() if z.lstrip().startswith(("buchen", "tag", "zeit"))),
                        "kein Hilfe-Satz zu einzelnen Einträgen am Tag")


if __name__ == "__main__":
    unittest.main()
