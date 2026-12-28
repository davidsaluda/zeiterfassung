# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Seite „Tag“ mit laufender Stempeluhr und Sprung „Gleitzeit“ der Übersicht (Wunsch vom 23.11.2026).

Die Rechnung (laufende Minuten nach Pausenregel, Karte und Zeile des Tages) läuft in Node mit den echten Funktionen der Oberfläche,
fester Uhr (23.11.2026, 18:15) und erfundenem Stand der Stempeluhr; was am DOM hängt, prüfen Ausschnitte des Quelltexts."""
import functools
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from testhilfen import WANDUHR_OHNE_VERSATZ  # noqa: E402
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
@functools.lru_cache(maxsize=None)
def live(datum: str, beginn: str, art: str = "ho") -> list:
    """Stücke „live“ von GET /api/stempel für eine Uhr seit beginn am datum an einem sonst leeren Tag (Tagesrechnung des Dienstes)."""
    from daten import stempel
    from tests.vorlage import frisch
    db, b = frisch(), datetime.fromisoformat(f"{datum}T{beginn}")
    stempel.start(db, art, b)
    return stempel.status(db, b)["live"]

HEUTE, GESTERN = "2026-11-23", "2026-11-22"
# Tag aus GET /woche mit einem Eintrag 06:03–12:13 (Pause 0:10, gebucht 6:00) und Soll 7:48
TAG = {"datum": HEUTE, "tag": 23, "wt": "Mo", "ist_min": 360, "ist_soll_min": 360, "arbeit_min": 468, "soll_min": 468, "ho": "06:00", "dst": "", "art": ""}


def _zeilen(js: str, *anfaenge: str) -> list:
    """Einzeilige Festlegungen (const …) aus js, die mit einem der anfaenge beginnen."""
    return [z for z in js.splitlines() if z.startswith(anfaenge)]


def rechnen(stempel, tag: dict) -> dict:
    """Ruft laufendeMinuten und tagLaufendHtml in Node auf (Uhr steht auf 23.11.2026, 18:15). stempel: Stand von GET /stempel oder None.
    Rückgabe: {minuten, karte, zeile}."""
    darst, grund, dauer = lesen("darstellung.js"), lesen("grundlage.js"), lesen("bausteine/dauer.js")
    uhr, blatt, navi = lesen("stempeluhr.js"), lesen("bausteine/tagblatt.js"), lesen("bausteine/zeitnavi.js")
    prog = "\n".join([
        "const FEST = new Date(2026, 10, 23, 18, 15).getTime(), D = Date;",
        "Date = class extends D { constructor(...a) { a.length ? super(...a) : super(FEST); } static now() { return FEST; } };",
        "const KONFIG = {pausen: [[360, 30]]}; const heute = new Date();",
        f"let stempelDaten = {json.dumps(stempel)}; if (stempelDaten) stempelDaten.t0 = Date.now();",
        *_zeilen(darst, "const pad ", "const iso ", "const saldoKlasse ", "const hhmm ", "const pauseAuto "),
        *_zeilen(grund, "const esc ", "const kl ", "const md ", "const wertZeile ", "const BEFREIT_NAME "), "const ARTEN = {};",
        *_zeilen(dauer, "const ZEITFORMAT_DEZIMAL", "const MINUTEN_JE_STUNDE", "const HUNDERTSTEL"), block(dauer, "function zeitText("),
        block(navi, "function zeitHeuteIso("),
        WANDUHR_OHNE_VERSATZ, block(uhr, "function stempelFrueher("), *_zeilen(uhr, "const stempelHeute ", "const stempelOrt ", "function stempelSekunden(", "const stempelMinuten "),
        block(uhr, "function laufendeMinuten("), block(uhr, "function stueckWert("),
        block(blatt, "function tagKarteHtml("),
        *_zeilen(blatt, "const tagMitLaufend ", "const kappzeitZeile ", "const VOR_ERFASSUNG ", "const ohneSollName ", "const KD_AUFGEFUELLT ", "const BEFREIT_GEKAPPT "), block(blatt, "function befreitHinweis("), block(blatt, "function laufendZeileHtml("), block(blatt, "function tagLaufendHtml("),
        f"const r = tagLaufendHtml({json.dumps(tag)}, 'Heute'); console.log(JSON.stringify({{minuten: laufendeMinuten(), ...r}}));"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def laeuft(minuten: int, datum: str = HEUTE, beginn: str = "17:36", art: str = "ho") -> dict:
    """Stand von GET /stempel: Uhr läuft seit beginn am datum, schon minuten Minuten (und 5 Sekunden)."""
    return {"laeuft": True, "art": art, "start": f"{datum}T{beginn}:00", "start_text": beginn, "start_datum": datum, "sekunden": minuten * 60 + 5, "heute": {},
            "live": live(datum, beginn, art)}


@MIT_NODE
class BefreitGekappt(unittest.TestCase):
    """U19: Zählt von der Dienstbefreiung weniger als eingetragen (Tagessoll mit Arbeit erreicht), nennt die Karte beides und dass der Rest nicht zählt."""

    def test_gekappt_nennt_eingetragen_und_gezaehlt(self):
        tag = {**TAG, "ist_soll_min": 468, "befreit_min": 108, "befreit": "01:48", "befreit_eingetragen": 180, "befreit_gekappt": True}
        karte = rechnen(None, tag)["karte"]
        self.assertIn("Dienstbefreiung 01:48 gezählt, 03:00 eingetragen. Sie zählt nur bis zum Tagessoll.", karte)

    def test_voller_tag_gekappt_auf_null(self):
        tag = {**TAG, "befreit_min": 0, "befreit": "", "befreit_eingetragen": 60, "befreit_gekappt": True}
        self.assertIn("Dienstbefreiung 00:00 gezählt, 01:00 eingetragen.", rechnen(None, tag)["karte"])

    def test_ohne_kappung_wie_bisher(self):
        tag = {**TAG, "befreit_min": 60, "befreit": "01:00", "befreit_eingetragen": 60, "befreit_gekappt": False}
        karte = rechnen(None, tag)["karte"]
        self.assertIn("davon Dienstbefreiung 01:00", karte)
        self.assertNotIn("eingetragen", karte)


@MIT_NODE
class LaufendAufDemTag(unittest.TestCase):
    """Heute zählt die laufende Zeit in Ist und Saldo der Karte mit, darunter steht eine Zeile „läuft“."""

    def test_kappzeit_zeile(self):
        """Kappzeit des Tages (Auftrag 25.11.2026) steht als eigene Zeile mit Grund unter Soll und Ist, Text maskiert; ohne Kappzeit keine Zeile."""
        r = rechnen(None, {**TAG, "kappzeit": "01:30", "kappzeit_min": 90, "kappzeit_grund": "vor 06:00 <b>"})
        self.assertIn('id="tag-kappzeit"><span>Kappzeit</span><b>01:30 <small>(vor 06:00 &lt;b&gt;)</small></b>', r["karte"])
        self.assertNotIn("tag-kappzeit", rechnen(None, TAG)["karte"])
        self.assertIn("wertZeile(", _zeilen(lesen("bausteine/tagblatt.js"), "const kappzeitZeile ")[0])   # Baustein statt eigenem HTML

    def test_eintrag_und_laufende_zeit(self):
        r = rechnen(laeuft(39), TAG)
        self.assertEqual(r["minuten"], 39)
        self.assertIn("<span>Ist</span><b>06:39</b>", r["karte"])                     # 6:00 gebucht + 0:39 laufend
        self.assertIn(">−01:09</b>", r["karte"])                                      # Saldo 6:39 − 7:48
        self.assertIn("HO seit 17:36", r["zeile"])
        self.assertIn("läuft", r["zeile"])
        self.assertIn('data-klick="stempelBlatt"', r["zeile"])                         # Tippen öffnet die Stempeluhr
        self.assertNotIn("data-d=", r["zeile"])                                        # kein Tag: nicht bearbeitbar wie ein fertiger Eintrag
        self.assertIn(">00:39<", r["zeile"])

    def test_buero_zeile(self):
        self.assertIn("Büro seit 17:36", rechnen(laeuft(5, art="dst"), TAG)["zeile"])

    def test_pause_nach_regel_wie_beim_gehen(self):
        """Pausenregel auf die Dauer des laufenden Blocks wie stempel.stop: bis 6:00 keine Pause, darüber anteilig, höchstens 0:30."""
        self.assertEqual(rechnen(laeuft(360), TAG)["minuten"], 360)
        self.assertEqual(rechnen(laeuft(385), TAG)["minuten"], 360)
        self.assertEqual(rechnen(laeuft(400, beginn="08:00"), TAG)["minuten"], 370)   # 17:36 + 6:40 läge nach 23:59 (Ende des Tages)

    def test_gerade_gestartet(self):
        r = rechnen(laeuft(0), TAG)
        self.assertEqual(r["minuten"], 0)
        self.assertIn("läuft", r["zeile"])                                             # auch in der ersten Minute sichtbar
        self.assertIn("<span>Ist</span><b>06:00</b>", r["karte"])

    def test_seit_mitternacht_des_vortags_zaehlt_fuer_den_vortag(self):
        r = rechnen(laeuft(40, datum=GESTERN, beginn="23:30"), TAG)
        self.assertEqual(r["minuten"], 0)
        self.assertEqual(r["zeile"], "")
        self.assertIn("<span>Ist</span><b>06:00</b>", r["karte"])

    def test_anderer_tag_ohne_live(self):
        r = rechnen(laeuft(39), {**TAG, "datum": GESTERN, "tag": 22, "wt": "So"})
        self.assertEqual(r["zeile"], "")
        self.assertIn("<span>Ist</span><b>06:00</b>", r["karte"])

    def test_ohne_laufende_uhr(self):
        r = rechnen({"laeuft": False, "heute": {}}, TAG)
        self.assertEqual((r["minuten"], r["zeile"]), (0, ""))
        self.assertIn("<span>Ist</span><b>06:00</b>", r["karte"])

    def test_ohne_stand_der_uhr(self):
        """Vor dem ersten GET /stempel (stempelDaten null) zeigt die Karte den gebuchten Stand."""
        r = rechnen(None, TAG)
        self.assertEqual((r["minuten"], r["zeile"]), (0, ""))


@MIT_NODE
class FokusBleibtImTakt(unittest.TestCase):
    """Die Zeile „läuft“ ist ein Knopf und wird jede Minute neu geschrieben: ein Fokus darauf darf dabei nicht nach body fallen."""

    def tick(self, fokus_in_zeile: bool) -> list:
        """Ruft tagLaufend zweimal mit verschiedenen Minuten auf; Rückgabe: an welchen Elementen focus() lief (Namen)."""
        prog = "\n".join([
            "const fokus = [], el = name => ({name, kinder: [], set innerHTML(h) { const z = this, k = {name: name + '-knopf:' + h, closest: s => s === '#tag-' + name ? z : null,",
            "  focus: o => fokus.push([k.name, o])}; this.kinder = [k]; }, querySelector(s) { return s === '.laufend' ? this.kinder[0] || null : null; }});",
            "const K = el('karte'), Z = el('laufend');",
            "const $ = s => s === '#tag-karte' ? K : s === '#tag-laufend' ? Z : null;",
            "let m = 39; const tagLaufendHtml = () => ({karte: 'k' + m, zeile: 'z' + m}); let tagLiveStand = {t: {}, titel: ''};",
            "const document = {activeElement: {closest: () => null}};",
            block(lesen("bausteine/tagblatt.js"), "function tagLaufend("),
            f"tagLaufend(); if ({json.dumps(fokus_in_zeile)}) document.activeElement = Z.kinder[0]; m = 40; tagLaufend();",
            "console.log(JSON.stringify(fokus.map(([n, o]) => [n, !!(o && o.preventScroll)])));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    def test_fokus_wandert_auf_die_neue_zeile(self):
        self.assertEqual(self.tick(True), [["laufend-knopf:z40", True]])

    def test_ohne_fokus_kein_fokus(self):
        self.assertEqual(self.tick(False), [])


class Anbindung(unittest.TestCase):
    """Takt, Neuzeichnen und Sprung aus der Übersicht (Quelltext)."""

    def test_takt_und_stempelanzeige_zeichnen_den_tag_nach(self):
        self.assertIn("tagLaufend();", block(lesen("stempeluhr.js"), "function gleitzeitLaufend("))

    def test_seite_tag_hat_platz_fuer_karte_und_zeile(self):
        seite = block(lesen("seiten/tag.js"), "async function seiteTag(")
        self.assertIn('id="tag-karte"', seite)
        self.assertIn('id="tag-laufend"', seite)
        self.assertIn("tagLaufend()", seite)                                           # gleich nach dem Zeichnen, nicht erst im nächsten Takt

    def test_kein_aria_live_am_tickenden_wert(self):
        self.assertNotIn("aria-live", block(lesen("bausteine/tagblatt.js"), "function laufendZeileHtml("))

    def test_gleitzeit_kachel_springt_zum_verlauf(self):
        start = lesen("seiten/start.js")
        self.assertRegex(start, r'return kachel\("Gleitzeit", .*WOCHE_GLEITZEIT, "k-gleitzeit", "gleitzeit", verlauf\)')
        self.assertIn('const WOCHE_GLEITZEIT = "woche/gleitzeit";', lesen("bausteine/gleitzeit_verlauf.js"))
        self.assertRegex(start, r'return kachel\("Diese Woche", .*"woche", "k-woche", "woche", balken\)')   # ohne Verlauf, mit Balken (Plan 09.12.2026)
        woche = block(lesen("seiten/woche.js"), "async function seiteWoche(")
        self.assertIn('hashTeile()[1] === "gleitzeit"', woche)
        self.assertIn('id="gz-verlauf-titel"', lesen("bausteine/gleitzeit_verlauf.js"))


if __name__ == "__main__":
    unittest.main()
