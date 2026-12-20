# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Lücke zwischen Einträgen deckt die Pflichtpause (Meldung vom 02.12.2026): 06:00–12:30 gebucht, um 13:15 wieder „Kommen“. Die Lücke
12:30–13:15 zählt an (Zählregel Pause und Kappzeit), auch bei laufender Uhr (live = gebucht): keine Regelpause am Eintrag, nicht in
Tag, Woche und Monat, schon in der Minute des Kommens. Pause nach dem letzten Eintrag ist keine Lücke.
Dazu „Pause von Hand 0“ (Entscheidung des Entwicklers 02.12.2026): ein Eintrag mit ausdrücklich 0 bekommt keine Pflichtpause, der Rest geht von den
anderen ab; haben alle 0, gilt keine. Leeres Feld = Regel."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import konfig, stempel  # noqa: E402
from kern import bericht, regeln  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402
from vorlage import frisch  # noqa: E402
from webtext import block, lesen  # noqa: E402

TAG, ALT = date(2026, 12, 2), date(2026, 11, 20)          # nach und vor regeln.KAPPZEIT_AB
KW = TAG.isocalendar()[1]


def um(uhr: str, d: date = TAG) -> datetime:
    """Zeitpunkt uhr (hh:mm) am Tag d."""
    return datetime.fromisoformat(f"{d.isoformat()}T{uhr}")


def m(uhr: str) -> int:
    """Uhrzeit hh:mm als Minuten ab Mitternacht."""
    h, mi = uhr.split(":")
    return int(h) * 60 + int(mi)


AUS = regeln.PAUSE_AUS                                     # Pause von Hand ausdrücklich 0


def rechnen(bloecke, d: date = TAG) -> tuple:
    """(Minuten netto je Block, Pause je Block) der Tagesrechnung für Blöcke [(Kommen, Gehen, Pause von Hand; 0 = leer, AUS = ausdrücklich 0)]."""
    liste = [["ho", m(k), m(g), p, 0] for k, g, p in bloecke]
    return [e[4] for e in regeln.tag_rechnen(liste, d, 0)[0]], regeln.pausen_je_eintrag(liste, d, 0)


class TagesrechnungMitLuecke(unittest.TestCase):
    """regeln.tag_rechnen: die Lücke zwischen den Einträgen zählt auf die Pflichtpause an."""

    def test_luecke_45_deckt_die_pause(self):
        self.assertEqual(rechnen([("06:00", "12:30", 0), ("13:15", "15:00", 0)]), ([390, 105], [0, 0]))

    def test_gerade_wieder_gekommen(self):
        """Minute des Kommens: der neue Block ist noch 0 Minuten lang, die Lücke davor zählt trotzdem schon."""
        self.assertEqual(rechnen([("06:00", "12:30", 0), ("13:15", "13:15", 0)]), ([390, 0], [0, 0]))

    def test_ein_eintrag_ueber_sechs_stunden(self):
        """Ohne zweiten Eintrag keine Lücke: Pause nach dem letzten Eintrag zählt nicht, die Regel zieht 30 Minuten ab."""
        self.assertEqual(rechnen([("06:00", "12:30", 0)]), ([360], [30]))

    def test_luecke_kuerzer_rest_vom_letzten(self):
        self.assertEqual(rechnen([("06:00", "12:30", 0), ("12:50", "15:00", 0)]), ([390, 120], [0, 10]))

    def test_luecke_genau_30(self):
        self.assertEqual(rechnen([("06:00", "12:30", 0), ("13:00", "15:00", 0)]), ([390, 120], [0, 0]))

    def test_leere_pause_rest_vom_zweiten(self):
        self.assertEqual(rechnen([("06:00", "12:30", 0), ("12:40", "15:00", 0)]), ([390, 120], [0, 20]))

    def test_drei_eintraege(self):
        self.assertEqual(rechnen([("06:00", "10:00", 0), ("10:10", "13:00", 0), ("13:10", "16:00", 0)]), ([240, 170, 160], [0, 0, 10]))

    def test_vor_kappzeit_ab_unveraendert(self):
        self.assertEqual(rechnen([("06:00", "12:30", 0), ("13:15", "15:00", 0)], ALT), ([390, 105], [0, 0]))
        self.assertEqual(rechnen([("06:00", "12:30", 0)], ALT), ([360], [30]))

    def test_block_ab_ende_der_regelzeit_dehnt_nicht(self):
        """Ein 0-Minuten-Block nach dem Ende der Regelarbeitszeit macht die Zeit bis dahin nicht zur Lücke."""
        self.assertEqual(rechnen([("06:00", "12:30", 0), ("20:00", "20:00", 0)]), ([360, 0], [30, 0]))


class PauseNullJeEintrag(unittest.TestCase):
    """Pause von Hand ausdrücklich 0 schaltet die Pflichtpause für diesen Eintrag aus (Entscheidung des Entwicklers 02.12.2026)."""

    def test_a_null_b_leer(self):
        self.assertEqual(rechnen([("06:00", "12:30", AUS), ("12:30", "16:00", 0)]), ([390, 180], [0, 30]))

    def test_nur_a_mit_null(self):
        self.assertEqual(rechnen([("06:00", "14:00", AUS)]), ([480], [0]))

    def test_alle_null_keine_pflichtpause(self):
        self.assertEqual(rechnen([("06:00", "10:00", AUS), ("10:00", "16:00", AUS)]), ([240, 360], [0, 0]))

    def test_rest_vom_letzten_ohne_null(self):
        self.assertEqual(rechnen([("06:00", "09:00", 0), ("09:00", "12:00", 0), ("12:00", "16:00", AUS)]), ([180, 150, 240], [0, 30, 0]))

    def test_leer_bleibt_regel(self):
        self.assertEqual(rechnen([("06:00", "14:00", 0)]), ([450], [30]))

    def test_vor_kappzeit_ab(self):
        self.assertEqual(rechnen([("06:00", "14:00", AUS)], ALT), ([480], [0]))

    def test_tagesgrenze_kappt_weiter(self):
        """Schritt 3 bleibt: über 10 Stunden netto ohne Freigabe verfällt auch bei Pause 0."""
        self.assertEqual(rechnen([("06:00", "17:00", AUS)])[0], [600])


class PauseNullGespeichert(unittest.TestCase):
    """Stempeluhr und Formular unterscheiden leer (Regel) und ausdrücklich 0; die Seite Tag zeigt „00:00“ als Pause von Hand."""

    def setUp(self):
        """Frische Test-Datenbank."""
        self.db = frisch()

    def _eintraege(self) -> list:
        """Einträge von heute auf der Seite Tag (ohne laufende Uhr)."""
        a = stempel.mit_eintraegen(self.db, bericht.woche(self.db, TAG.year, KW), "hhmm", seite_tag=True)
        return next(z for z in a["tage"] if z["datum"] == TAG.isoformat())["eintraege"]

    def test_gehen_mit_null(self):
        stempel.start(self.db, "ho", um("06:00"))
        stempel.stop(self.db, um("14:00"), pause_min=0)
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 480)
        self.assertEqual([(e["dauer"], e["pause"], e["hand"]) for e in self._eintraege()], [("08:00", "", "00:00")])

    def test_gehen_leer(self):
        stempel.start(self.db, "ho", um("06:00"))
        stempel.stop(self.db, um("14:00"))
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 450)

    def test_a_null_dann_b_gestempelt(self):
        stempel.start(self.db, "ho", um("06:00"))
        stempel.stop(self.db, um("12:30"), pause_min=0)
        stempel.start(self.db, "ho", um("12:30"))
        stempel.stop(self.db, um("16:00"))
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 570)                    # A 6:30 ohne Pflichtpause + B 3:30 minus 30
        self.assertEqual([(e["dauer"], e["pause"]) for e in self._eintraege()], [("06:30", ""), ("03:00", "00:30")])

    def test_bloecke_null_und_leer(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "eintraege": [
            {"art": "ho", "kommen": "06:00", "gehen": "12:30", "pause": "00:00"}, {"art": "ho", "kommen": "12:30", "gehen": "16:00", "pause": ""}]})
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 570)
        self.assertEqual([e["hand"] for e in self._eintraege()], ["00:00", ""])

    def test_formular_null_dann_stempel(self):
        """Ein Tag ohne gemerkte Liste (Formular Kommen–Gehen) behält die ausdrückliche 0 beim nächsten Gehen."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "06:00", "gehen": "12:30", "pause": "00:00", "ort": "ho"})
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 390)
        stempel.start(self.db, "ho", um("12:30"))
        stempel.stop(self.db, um("16:00"))
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 570)

    def test_formular_null_kurz_dann_stempel_null(self):
        """Ausdrückliche 0 an einem kurzen Formular-Eintrag bleibt 0, auch wenn sie dort nichts ausmacht: haben alle 0, gilt keine Pflichtpause."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "12:00", "pause": "00:00", "ort": "ho"})
        stempel.start(self.db, "ho", um("12:00"))
        stempel.stop(self.db, um("14:30"), pause_min=0)
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 390)

    def test_formular_pause_von_hand_wie_regel_bleibt(self):
        """Eine eingetragene Pause von Hand (30) bleibt Pause von Hand, auch wenn sie so lang ist wie die Pflichtpause."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "07:00", "gehen": "15:00", "pause": "00:30", "ort": "ho"})
        stempel.start(self.db, "ho", um("16:00"))
        stempel.stop(self.db, um("17:00"))
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 510)

    def test_formular_leer_dann_stempel_luecke_zaehlt(self):
        """Formular mit leerer Pause: die Pflichtpause ist keine Pause von Hand; die Lücke zum nächsten Eintrag zählt an."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "07:00", "gehen": "15:00", "ort": "ho"})
        stempel.start(self.db, "ho", um("16:00"))
        stempel.stop(self.db, um("17:00"))
        self.assertEqual(stempel._tag_von(self.db, TAG).ho, 540)


class PauseNullGrenzen(unittest.TestCase):
    """Gespeicherte Einträge: nur PAUSE_AUS und nur mit Uhrzeit; eine Tageszeile mit Pause −1 ab KAPPZEIT_AB wird kein „Pause aus“."""

    def test_eintrag_gueltig(self):
        self.assertTrue(stempel._eintrag_gueltig(["ho", 360, 840, AUS, 480]))
        self.assertFalse(stempel._eintrag_gueltig(["ho", 360, 840, -2, 480]))
        self.assertFalse(stempel._eintrag_gueltig(["ho", stempel.OHNE, stempel.OHNE, AUS, 480]))

    def test_tageszeile_pause_minus_eins_ab_kappzeit(self):
        self.assertEqual(stempel._aus_dem_tag(regeln.Tag(TAG, ho=480, kommen=360, gehen=840, pause=-1)), [])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class VorschauGleichKern(unittest.TestCase):
    """tagRechnen (darstellung.js) rechnet dieselben Fälle wie regeln.tag_rechnen (Pause 0, Block in der Minute des Kommens, Block außerhalb)."""

    FAELLE = [[("06:00", "12:30", 0), ("13:15", "13:15", 0)], [("06:00", "12:30", 0), ("20:00", "20:00", 0)],
              [("06:00", "12:30", "AUS"), ("12:30", "16:00", 0)], [("06:00", "14:00", "AUS")], [("06:00", "10:00", "AUS"), ("10:00", "16:00", "AUS")],
              [("06:00", "09:00", 0), ("09:00", "12:00", 0), ("12:00", "16:00", "AUS")], [("04:00", "05:00", 0), ("06:00", "13:00", 0)],
              [("06:00", "12:30", 0), ("12:50", "15:00", 0)]]

    def test_gleich(self):
        darstellung = lesen("darstellung.js")
        zeilen = [z for z in darstellung.splitlines() if z.startswith(("const pauseAuto ", "const KAPPZEIT_AB ", "const REGELZEIT_VORGABE ", "const TAGESGRENZE_VORGABE ", "const PAUSE_AUS ", "const kappRegeln "))]
        faelle = [[{"k": m(k), "g": m(g), "p": -1 if p == "AUS" else p} for k, g, p in f] for f in self.FAELLE]
        prog = "\n".join([f"const KONFIG = {{pausen: {json.dumps(konfig.fuer(TAG)['pausen'])}}}; const ACHSE_TAGE = {{}};",
                          *zeilen, block(darstellung, "function aufAchse("),
                          block(darstellung, "function tagRechnen("),
                          f"console.log(JSON.stringify({json.dumps(faelle)}.map(b => {{ const r = tagRechnen(b, 0, '{TAG.isoformat()}', false); "
                          "return [b.map(x => x.m), r.pause]; })));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        erwartet = []
        for f in self.FAELLE:
            netto, pausen = rechnen([(k, g, AUS if p == "AUS" else p) for k, g, p in f])
            erwartet.append([netto, sum(pausen)])
        self.assertEqual(json.loads(lauf.stdout), erwartet)

    # Überlappende Einträge (Sync, alte Daten), auch unsortiert: gleiches Kommen, gleiche Spanne, Pause von Hand, Ort, Kappzeit, Tagesgrenze
    UEBERLAPPT = [[("ho", "06:00", "12:00", 0), ("dst", "10:00", "14:00", 0)], [("ho", "08:00", "09:00", 0), ("ho", "06:00", "16:00", 0)],
                  [("ho", "06:00", "10:00", 0), ("dst", "06:00", "15:00", 0)], [("ho", "06:00", "14:00", 0), ("dst", "06:00", "14:00", 30)],
                  [("dst", "06:00", "14:00", "AUS"), ("ho", "06:00", "14:00", 0)], [("dst", "07:00", "15:00", 0), ("ho", "07:00", "15:00", 0)],
                  [("ho", "15:00", "21:00", 0), ("dst", "19:00", "22:00", 0)], [("ho", "06:00", "16:00", 0), ("dst", "08:00", "09:00", 45)],
                  [("ho", "06:00", "17:00", 0), ("dst", "12:00", "19:00", 0)], [("dst", "05:00", "07:00", 0), ("ho", "04:00", "06:30", 0)],
                  # längerer Block zuerst (nicht nur durch den Ort), gleiche Spanne mit HO vorne (Ort entscheidet)
                  [("ho", "06:00", "15:00", 0), ("dst", "06:00", "10:00", 0)], [("ho", "07:00", "15:00", 0), ("dst", "07:00", "15:00", 0)]]

    def test_ueberlappend_gleich(self):
        """Überlappende Einträge zählen in der Vorschau wie im Kern einmal: Minuten je Eintrag (Reihenfolge der Eingabe), Pause und Kappzeit."""
        darstellung = lesen("darstellung.js")
        zeilen = [z for z in darstellung.splitlines() if z.startswith(("const pauseAuto ", "const KAPPZEIT_AB ", "const REGELZEIT_VORGABE ", "const TAGESGRENZE_VORGABE ", "const PAUSE_AUS ", "const kappRegeln "))]
        faelle = [[{"art": a, "k": m(k), "g": m(g), "p": -1 if p == "AUS" else p, "i": i} for i, (a, k, g, p) in enumerate(f)] for f in self.UEBERLAPPT]
        prog = "\n".join([f"const KONFIG = {{pausen: {json.dumps(konfig.fuer(TAG)['pausen'])}}}; const ACHSE_TAGE = {{}};",
                          *zeilen, block(darstellung, "function aufAchse("), block(darstellung, "function tagRechnen("),
                          f"console.log(JSON.stringify({json.dumps(faelle)}.map(b => {{ const r = tagRechnen(b, 0, '{TAG.isoformat()}', false); "
                          "return [[...b].sort((x, y) => x.i - y.i).map(x => x.m), r.pause, r.kapp]; })));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        erwartet = []
        for f in self.UEBERLAPPT:
            liste = [[a, m(k), m(g), AUS if p == "AUS" else p, 0] for a, k, g, p in f]
            netto, kapp = regeln.tag_rechnen(liste, TAG, 0)
            erwartet.append([[e[4] for e in netto], sum(regeln.pausen_je_eintrag(liste, TAG, 0)), sum(kapp.values())])
        self.assertEqual(json.loads(lauf.stdout), erwartet)

    # Zeitumstellung: (Tag, [(Ort, Kommen, Gehen, Pause von Hand, echt)]); echt = [Kommen, Gehen] in echten Minuten (Merkmal stempel.ECHT), sonst Wanduhr
    HERBST, FRUEHJAHR = date(2026, 10, 25), date(2027, 3, 28)
    UMSTELLUNG = [
        (HERBST, [("ho", "01:00", "07:00", 0, None)]),                                            # über die doppelte Stunde, ein Block
        (HERBST, [("ho", "06:00", "12:00", 0, None), ("dst", "12:15", "16:00", 0, None)]),        # nach dem Sprung, mit Lücke
        (HERBST, [("ho", "06:00", "12:00", 0, None), ("dst", "10:00", "14:00", 0, None)]),        # Wanduhr überlappt
        (HERBST, [("ho", "01:00", "05:00", 0, [60, 360]), ("dst", "02:30", "04:00", 0, [210, 300])]),     # echt, zweiter Block im Ersten
        (HERBST, [("ho", "01:00", "03:30", 0, [60, 270]), ("dst", "02:30", "06:00", 0, [150, 420])]),     # echt überlappt über die doppelte Stunde
        (HERBST, [("dst", "03:00", "09:00", "AUS", [240, 600]), ("ho", "03:00", "09:00", 0, [240, 600])]),  # gleiche Spanne, Pause 0 ausdrücklich
        (HERBST, [("ho", "22:00", "01:30", 0, [1320, 1590]), ("dst", "23:00", "02:00", 0, [1380, 1620])]),  # über Mitternacht, überlappt
        (HERBST, [("ho", "05:00", "18:30", 0, [360, 1170]), ("dst", "08:00", "09:00", 45, [540, 600])]),    # Tagesgrenze, Pause von Hand
        (FRUEHJAHR, [("ho", "01:00", "05:00", 0, None)]),                                         # fehlende Stunde
        (FRUEHJAHR, [("ho", "06:00", "12:00", 0, None), ("dst", "12:30", "17:00", 0, None)]),
        (FRUEHJAHR, [("ho", "01:00", "04:00", 0, [60, 180]), ("dst", "02:00", "05:00", 0, [120, 240])]),   # echt überlappt
        (FRUEHJAHR, [("dst", "06:00", "14:00", 0, None), ("ho", "06:00", "10:00", 0, None)]),
        (FRUEHJAHR, [("ho", "22:00", "01:30", 0, [1320, 1470]), ("dst", "23:30", "00:30", 0, [1410, 1440])]),    # über Mitternacht
    ]

    def test_zeitumstellung_gleich(self):
        """Am Tag der Zeitumstellung rechnet die Vorschau (ACHSE_TAGE aus stempel.wandsprung) wie der Kern mit stempel.achse_von."""
        darstellung = lesen("darstellung.js")
        zeilen = [z for z in darstellung.splitlines() if z.startswith(("const pauseAuto ", "const KAPPZEIT_AB ", "const REGELZEIT_VORGABE ", "const TAGESGRENZE_VORGABE ", "const PAUSE_AUS ", "const kappRegeln "))]
        faelle = [[d.isoformat(), [{"art": a, "k": m(k), "g": m(g) + (1440 if m(g) <= m(k) and not e else 0), "p": -1 if p == "AUS" else p, "i": i, **({"echt": e} if e else {})}
                                   for i, (a, k, g, p, e) in enumerate(f)]] for d, f in self.UMSTELLUNG]
        sprung = {d.isoformat(): stempel.wandsprung(d) for d, _ in self.UMSTELLUNG}
        prog = "\n".join([f"const KONFIG = {{pausen: {json.dumps(konfig.fuer(TAG)['pausen'])}}}; const ACHSE_TAGE = {json.dumps(sprung)};",
                          *zeilen, block(darstellung, "function aufAchse("), block(darstellung, "function tagRechnen("),
                          f"console.log(JSON.stringify({json.dumps(faelle)}.map(([d, b]) => {{ const r = tagRechnen(b, 0, d, false); "
                          "return [[...b].sort((x, y) => x.i - y.i).map(x => x.m), r.pause, r.kapp]; })));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        erwartet = []
        for d, f in self.UMSTELLUNG:
            achse = stempel.achse_von(d)
            self.assertIsNotNone(achse, f"{d} ohne Zeitumstellung")
            liste = [[a, *(e or [achse(m(k)), achse(m(g))]), AUS if p == "AUS" else p, 0] for a, k, g, p, e in f]
            netto, kapp = regeln.tag_rechnen(liste, d, 0, achse)
            erwartet.append([[x[4] for x in netto], sum(regeln.pausen_je_eintrag(liste, d, 0, achse)), sum(kapp.values())])
        self.assertEqual(json.loads(lauf.stdout), erwartet)

    def test_konstante_gleich(self):
        self.assertIn(f"const PAUSE_AUS = {AUS};", lesen("darstellung.js"))


class LaufendeUhrNachLuecke(unittest.TestCase):
    """Stempeluhr: 06:00–12:30 gebucht, Uhr läuft wieder ab 13:15."""

    def setUp(self):
        """Frische Test-Datenbank: 06:00–12:30 gebucht, Kommen um 13:15 (Uhr läuft)."""
        self.db = frisch()
        stempel.start(self.db, "ho", um("06:00"))
        stempel.stop(self.db, um("12:30"))
        stempel.start(self.db, "ho", um("13:15"))

    def _tag(self, jetzt: str, route=None) -> dict:
        """Tageszeile von heute aus GET /woche (Seite Tag und Woche) bzw. GET /monat zum Zeitpunkt jetzt."""
        if route == "monat":
            a = stempel.mit_eintraegen(self.db, bericht.monat(self.db, TAG.year, TAG.month), "hhmm", jetzt=um(jetzt))
        else:
            a = stempel.mit_eintraegen(self.db, bericht.woche(self.db, TAG.year, KW), "hhmm", seite_tag=True, jetzt=um(jetzt))
        return next(z for z in a["tage"] if z["datum"] == TAG.isoformat())

    def test_gebucht_bleibt_nach_dem_ersten_gehen(self):
        t = stempel._tag_von(self.db, TAG)
        self.assertEqual((t.ho, t.pause), (360, 30))

    def test_live_ab_der_minute_des_kommens(self):
        self.assertEqual(stempel.gehen_jetzt(self.db, um("13:15"), TAG), (390, 0))
        self.assertEqual(stempel.gehen_jetzt(self.db, um("14:00"), TAG), (435, 0))
        self.assertEqual(stempel.status(self.db, um("13:15"))["live"][0][:2], [0, 30])

    def test_eintrag_ohne_regelpause(self):
        for jetzt in ("13:15", "13:16", "15:00"):
            z = self._tag(jetzt)
            self.assertEqual([(e["dauer"], e["pause"]) for e in z["eintraege"]], [("06:30", "")], jetzt)
            self.assertEqual((z["eintraege_pause"], z["laufend_ausgleich_min"]), ("", 30), jetzt)

    def test_monat_zeigt_keine_regelpause(self):
        self.assertEqual(self._tag("14:00", "monat")["pause"], "00:00")

    def test_monat_meldet_die_gebuchte_pause_fuers_formular(self):
        z = self._tag("14:00", "monat")
        self.assertEqual((z["pause"], z.get("pause_gebucht")), ("00:00", "00:30"))

    def test_formular_bei_laufender_uhr_speichern_laesst_die_regel(self):
        """Nachbesserung 1: Das Formular belegt die gebuchte Pause vor (pause_gebucht) und merkt sie nur als eigene, wenn sie nicht die Regelpause
        der Spanne ist (pauseAuto, data-eigen); gespeichert mit leerem Feld bleibt A bei der Regel statt regeln.PAUSE_AUS."""
        z = self._tag("14:00", "monat")
        vorbelegt = z.get("pause_gebucht", z["pause"])
        eigen = m(vorbelegt) != regeln.pause_auto(m(z["gehen"]) - m(z["kommen"]), TAG)
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": z["kommen"], "gehen": z["gehen"],
                                "pause": vorbelegt if eigen else "", "ort": "ho"}, jetzt=um("14:00"))
        self.assertEqual([e[3] for e in stempel.einzeln(self.db, stempel._tag_von(self.db, TAG))], [0])
        self.assertIn("z.pause_gebucht ?? z.pause", lesen("bausteine/tagblatt.js"))

    def test_ohne_jetzt_wie_gebucht(self):
        """Exporte und Nachweis rechnen ohne jetzt: der gebuchte Stand."""
        a = stempel.mit_eintraegen(self.db, bericht.woche(self.db, TAG.year, KW), "hhmm", seite_tag=True)
        z = next(z for z in a["tage"] if z["datum"] == TAG.isoformat())
        self.assertEqual(([e["pause"] for e in z["eintraege"]], "laufend_ausgleich_min" in z), (["00:30"], False))

    def test_nach_dem_zweiten_gehen(self):
        stempel.stop(self.db, um("15:00"))
        t = stempel._tag_von(self.db, TAG)
        self.assertEqual(t.ho, 495)
        z = self._tag("15:30")
        self.assertEqual([(e["dauer"], e["pause"]) for e in z["eintraege"]], [("06:30", ""), ("01:45", "")])
        self.assertNotIn("laufend_ausgleich_min", z)

    def test_ohne_uhr_pause_nach_dem_letzten_ist_keine_luecke(self):
        stempel.verwerfen(self.db, um("13:20"))
        z = self._tag("14:00")
        self.assertEqual([e["pause"] for e in z["eintraege"]], ["00:30"])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class LaufendeZeileOhneDoppelteZeit(unittest.TestCase):
    """Seite Tag: Die Zeile „läuft“ zeigt nur die Zeit des laufenden Blocks; was die Lücke dem Eintrag davor zurückgibt, steht dort."""

    def test_ausgleich_abgezogen(self):
        blatt = lesen("bausteine/tagblatt.js")
        prog = "\n".join(["const zeitText = m => String(m);", "const laufendeMinuten = () => 31;",
                          "const tagKarteHtml = (t) => String(t.ist_min); const saldoKlasse = 0; const zeitHeuteIso = () => '2026-12-02'; const stempelHeute = () => true;",
                          "const laufendZeileHtml = m => 'z' + m;", *[z for z in blatt.splitlines() if z.startswith("const tagMitLaufend ")],
                          block(blatt, "function tagLaufendHtml("),
                          "const t = {datum: '2026-12-02', ist_min: 360, laufend_ausgleich_min: 30};",
                          "console.log(JSON.stringify([tagLaufendHtml(t, 'Heute', true), tagLaufendHtml(t, 'Heute')]));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        # Seite Tag (Einträge einzeln, der erste zeigt 06:30): „läuft“ 1; Seite Woche (Tageszeile wie gebucht 06:00): „läuft“ 31, zusammen 06:31
        self.assertEqual(json.loads(lauf.stdout), [{"karte": "391", "zeile": "z1"}, {"karte": "391", "zeile": "z31"}])

    def test_monatszeile_sagt_dass_die_pause_mit_der_uhr_gilt(self):
        """Monat und Woche addieren die laufenden Minuten nicht zum Ist: Ohne Hinweis ginge die Zeile 06:00–12:30, Pause 00:00, Ist 06:00 nicht auf."""
        zeile = next(z for z in lesen("darstellung.js").splitlines() if z.startswith("const uhrText "))
        hinweis = next(z for z in lesen("darstellung.js").splitlines() if z.startswith("const LAUFEND_PAUSE_HINWEIS "))
        prog = "\n".join(["const hhmm = m => '00:00';", hinweis, zeile,
                          "const z = {kommen: '06:00', gehen: '12:30', pause: '00:00'};",
                          "console.log(JSON.stringify([uhrText({...z, laufend_ausgleich_min: 30}), uhrText(z)]));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual(json.loads(lauf.stdout), ["06:00–12:30 · Pause 00:00 (Uhr läuft)", "06:00–12:30 · Pause 00:00"])


class EinsatzMitten(unittest.TestCase):
    """Einsatz mitten am Arbeitstag (Hilfe „Was ist Dienstbefreiung?“, Plan 09.12.2026, U20): die Lücke zwischen den Einträgen zählt als Pause."""

    def test_luecke_deckt_pflichtpause_und_befreiung_nur_bis_zum_soll(self):
        """08:00–10:30 und 13:30–17:00: 6:00 gearbeitet, keine Pflichtpause (Lücke 3:00); Dienstbefreiung höchstens 2:00 bis zum Tagessoll 8:00."""
        netto, pause = rechnen([("08:00", "10:30", 0), ("13:30", "17:00", 0)])
        self.assertEqual((netto, pause), ([150, 210], [0, 0]))
        d = date(2026, 12, 2)
        self.assertEqual(regeln.befreit_min(d, regeln.Tag(d, ho=sum(netto), befreit=180), [], []), 120)


if __name__ == "__main__":
    unittest.main()
