# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Pausen sichtbar (Entscheidung des Entwicklers 05.12.2026): regeln.pausen_aufschluesseln liefert, was die Tagesrechnung ohnehin rechnet, als Daten:
Lücken (von–bis), Pause von Hand, Pflichtpause je Eintrag, Kappzeit je Eintrag und Grund. Nur Anzeige; die Minuten netto bleiben (tag_rechnen)."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from datetime import datetime  # noqa: E402

from daten import konfig, stempel  # noqa: E402
from kern import bericht, regeln  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402
from vorlage import frisch  # noqa: E402
from tests.test_gegen_jahreswechsel_debug import MESZ, Uhr  # noqa: E402

TAG, ALT = date(2026, 12, 2), date(2026, 11, 20)          # nach und vor regeln.KAPPZEIT_AB
AUS = regeln.PAUSE_AUS


def m(uhr: str) -> int:
    """Uhrzeit hh:mm als Minuten ab Mitternacht (über 24:00 am Folgetag)."""
    h, mi = uhr.split(":")
    return int(h) * 60 + int(mi)


def liste_von(bloecke) -> list:
    """Einträge der Tagesrechnung aus [(Kommen, Gehen, Pause von Hand)] (Ort HO)."""
    return [["ho", m(k), m(g), p, 0] for k, g, p in bloecke]


def auf(bloecke, d: date = TAG, freigabe=0, achse=None) -> dict:
    """Aufschlüsselung der Blöcke [(Kommen, Gehen, Pause von Hand)] am Tag d."""
    return regeln.pausen_aufschluesseln(liste_von(bloecke), d, freigabe, achse)


class Aufschluesselung(unittest.TestCase):
    """Lücken, Pause von Hand, Pflichtpause und Kappzeit je Tag."""

    def test_luecke_erfuellt_die_regel(self):
        a = auf([("06:00", "12:30", 0), ("13:15", "15:00", 0)])
        self.assertEqual((a["luecke"], a["luecken"], a["soll"], a["pflicht"], a["keine"]), (45, [[m("12:30"), m("13:15")]], 30, 0, ""))
        self.assertEqual([b["pflicht"] for b in a["bloecke"]], [0, 0])

    def test_ohne_eintrag_in_der_regelzeit_eigene_liste(self):
        """Zwei Tage ganz außerhalb der Regelarbeitszeit teilen keine Liste der Lücken (Prüfrunde 3, Befund 7)."""
        a, b = auf([("04:00", "05:00", 0)]), auf([("21:00", "22:00", 0)])
        self.assertEqual((a["keine"], a["luecken"]), (regeln.KEINE_AUSSERHALB, []))
        a["luecken"].append([1, 2])
        self.assertEqual(b["luecken"], [])

    def test_rest_vom_letzten_eintrag(self):
        a = auf([("06:00", "12:30", 0), ("12:50", "15:00", 0)])
        self.assertEqual((a["luecke"], a["pflicht"]), (20, 10))
        self.assertEqual([(b["von"], b["bis"], b["pflicht"]) for b in a["bloecke"]], [(m("06:00"), m("12:30"), 0), (m("12:50"), m("15:00"), 10)])

    def test_reicht_der_letzte_nicht_auch_der_davor(self):
        a = auf([("06:00", "12:30", 0), ("12:30", "12:40", 0)])
        self.assertEqual([b["pflicht"] for b in a["bloecke"]], [20, 10])

    def test_pause_von_hand_zaehlt_an(self):
        a = auf([("06:00", "14:00", 20)])
        self.assertEqual((a["hand"], a["pflicht"], a["bloecke"][0]["hand"]), (20, 10, 20))

    def test_pause_von_hand_null(self):
        a = auf([("06:00", "12:30", AUS), ("12:30", "16:00", 0)])
        self.assertEqual([b["pflicht"] for b in a["bloecke"]], [0, 30])
        self.assertEqual(a["keine"], "")

    def test_alle_null_keine_pflichtpause(self):
        a = auf([("06:00", "10:00", AUS), ("10:00", "16:00", AUS)])
        self.assertEqual((a["keine"], a["pflicht"], a["soll"]), ("aus", 0, 0))

    def test_alle_null_luecke_bleibt_sichtbar(self):
        a = auf([("06:00", "10:00", AUS), ("10:30", "16:00", AUS)])
        self.assertEqual((a["keine"], a["luecken"], a["luecke"], a["pflicht"]), ("aus", [[m("10:00"), m("10:30")]], 30, 0))

    def test_kein_eintrag_in_der_regelzeit(self):
        a = auf([("20:30", "22:00", 0)])
        self.assertEqual((a["keine"], a["pflicht"], a["kapp"]["nach"]), ("ausserhalb", 0, 90))
        self.assertEqual(a["bloecke"][0]["kapp"], 90)

    def test_regel_nicht_erreicht(self):
        a = auf([("08:00", "13:00", 0)])
        self.assertEqual((a["spanne"], a["soll"], a["pflicht"], a["keine"]), (300, 0, 0, ""))

    def test_kappzeit_vor_dem_beginn(self):
        a = auf([("05:00", "13:00", 0)])
        self.assertEqual((a["kapp"]["vor"], a["spanne"], a["pflicht"]), (60, 420, 30))
        self.assertEqual((a["bloecke"][0]["kapp"], a["regelzeit"]), (60, [360, 1200]))

    def test_kappzeit_ueber_der_tagesgrenze_je_eintrag(self):
        a = auf([("06:00", "10:00", 0), ("10:00", "17:30", 0)])
        self.assertEqual((a["kapp"]["ueber"], [b["ueber"] for b in a["bloecke"]]), (60, [0, 60]))
        self.assertEqual(auf([("06:00", "10:00", 0), ("10:00", "17:30", 0)], freigabe=1)["kapp"]["ueber"], 0)

    def test_ueber_mitternacht(self):
        a = auf([("18:00", "25:00", 0)])
        self.assertEqual((a["kapp"]["nach"], a["bloecke"][0]["bis"], a["spanne"], a["soll"]), (300, m("25:00"), 120, 0))

    def test_herbstnacht_auf_der_achse(self):
        """Achse des Umstellungstags (Herbst: ab 03:00 Wanduhr eine Stunde mehr echte Minuten) bildet die Regelarbeitszeit ab."""
        achse = lambda w: w + 60 if w >= 180 else w                # noqa: E731
        a = auf([("08:00", "15:00", 0)], TAG, achse=achse)        # Kommen und Gehen in echten Minuten (Wanduhr 07:00–14:00)
        self.assertEqual((a["regelzeit"], a["spanne"], a["pflicht"]), ([420, 1260], 420, 30))

    def test_ueberlappende_eintraege_keine_luecke(self):
        a = auf([("06:00", "12:00", 0), ("11:00", "13:00", 0)])
        self.assertEqual((a["luecke"], a["luecken"]), (0, []))

    def test_ohne_uhrzeit_keine_aufschluesselung(self):
        self.assertIsNone(regeln.pausen_aufschluesseln([["ho", regeln.OHNE_UHRZEIT, regeln.OHNE_UHRZEIT, 0, 300]], TAG, 0))

    def test_vor_kappzeit_ab_keine(self):
        self.assertIsNone(auf([("06:00", "14:00", 0)], ALT))

    def test_zwei_stufen(self):
        """Pausenregel mit zwei Stufen (Teilzeit wie Vollzeit: die Regel hängt an der Spanne, nicht am Soll)."""
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})
        self.addCleanup(konfig.zuruecksetzen)
        a = auf([("06:00", "16:00", 0)])
        self.assertEqual((a["soll"], a["pflicht"], a["stufen"]), (45, 45, [[360, 30], [540, 45]]))

    def test_null_minuten(self):
        a = auf([("08:00", "08:00", 0)])
        self.assertEqual((a["spanne"], a["soll"], a["pflicht"], a["luecken"]), (0, 0, 0, []))

    def test_gleich_wie_die_tagesrechnung(self):
        """Pflichtpause plus Pause von Hand je Eintrag ist die Pause je Eintrag der Tagesrechnung; die Minuten netto ändern sich nicht."""
        faelle = [[("06:00", "12:30", 0), ("12:50", "15:00", 0)], [("05:00", "13:00", 15)], [("06:00", "10:00", 0), ("10:00", "17:30", 0)],
                  [("06:00", "12:30", AUS), ("12:30", "16:00", 0)], [("13:00", "15:00", 0), ("06:00", "12:00", 0)]]
        for bloecke in faelle:
            with self.subTest(bloecke=bloecke):
                liste = liste_von(bloecke)
                a = regeln.pausen_aufschluesseln(liste, TAG, 0)
                pausen = regeln.pausen_je_eintrag(liste, TAG, 0)
                je = {(e[1], e[2]): p for e, p in zip(liste, pausen)}
                self.assertEqual([je[(b["von"], b["bis"])] for b in a["bloecke"]], [max(0, b["hand"]) + b["pflicht"] for b in a["bloecke"]])
                self.assertEqual(sum(b["pflicht"] for b in a["bloecke"]), a["pflicht"])



def um(uhr: str, d: date = TAG) -> datetime:
    """Zeitpunkt uhr (hh:mm) am Tag d."""
    return datetime.fromisoformat(f"{d.isoformat()}T{uhr}")


class LeisteImTag(unittest.TestCase):
    """GET /woche für die Seite Tag (stempel.mit_eintraegen mit seite_tag) trägt je Tag mit Uhrzeit „pausen“: Leiste und Text."""

    def setUp(self):
        """Frische Test-Datenbank."""
        self.db = frisch()

    def tag(self, jetzt=None) -> dict:
        """Tageszeile des Testtags auf der Seite Tag."""
        a = stempel.mit_eintraegen(self.db, bericht.woche(self.db, TAG.year, TAG.isocalendar()[1]), "hhmm", seite_tag=True, jetzt=jetzt)
        return next(z for z in a["tage"] if z["datum"] == TAG.isoformat())

    def speichern(self, *bloecke):
        """Speichert die Blöcke (Kommen, Gehen, Pause von Hand als Text) am Testtag."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "eintraege": [{"art": a, "kommen": k, "gehen": g, "pause": p} for a, k, g, p in bloecke]})

    def test_luecke_erfuellt(self):
        self.speichern(("ho", "06:00", "12:30", ""), ("dst", "13:15", "15:00", ""))
        p = self.tag()["pausen"]
        self.assertEqual(p["text"], "Pause 00:45 = Lücke 00:45 + Pause von Hand 00:00 + Pflichtpause 00:00 · Regel 30 min über 6 Std.: durch Lücke erfüllt")
        self.assertEqual((p["von"], p["bis"], p["luecken"]), (m("06:00"), m("20:00"), [[m("12:30"), m("13:15")]]))
        self.assertEqual([s[2] for s in p["bloecke"][0]["stuecke"]], ["ho"])
        self.assertEqual(p["marken"][0], [m("06:00"), "06"])

    def test_rest_vom_letzten(self):
        self.speichern(("ho", "06:00", "12:30", ""), ("ho", "12:50", "15:00", ""))
        p = self.tag()["pausen"]
        self.assertEqual(p["text"], "Pause 00:30 = Lücke 00:20 + Pause von Hand 00:00 + Pflichtpause 00:10 · Regel 30 min über 6 Std.: 00:10 vom Eintrag 12:50–15:00 abgezogen")
        self.assertEqual(p["bloecke"][1]["stuecke"], [[m("12:50"), m("14:50"), "ho"], [m("14:50"), m("15:00"), "pflicht"]])

    def test_kappzeit_grau_und_im_text(self):
        self.speichern(("dst", "05:00", "13:00", ""))
        p = self.tag()["pausen"]
        self.assertEqual(p["bloecke"][0]["stuecke"], [[m("05:00"), m("06:00"), "kapp"], [m("06:00"), m("12:30"), "dst"], [m("12:30"), m("13:00"), "pflicht"]])
        self.assertEqual(p["von"], m("05:00"))
        self.assertEqual([t for _, t in p["marken"]], ["06", "08", "10", "12", "14", "16", "18", "20"])   # gerade Stunden, Ende der Regelzeit mit Marke
        self.assertTrue(p["text"].endswith(" · Kappzeit 01:00 (vor 06:00)"), p["text"])

    def test_pause_von_hand_null_und_nicht_erreicht(self):
        self.speichern(("ho", "06:00", "14:00", "00:00"))
        self.assertTrue(self.tag()["pausen"]["text"].endswith("keine Pflichtpause (Pause von Hand 0)"))
        self.speichern(("ho", "08:00", "12:00", ""))
        self.assertTrue(self.tag()["pausen"]["text"].endswith("nicht erreicht (Spanne 04:00 Std.)"))

    def test_ohne_uhrzeit_keine_leiste(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "eintraege": [{"art": "ho", "dauer": "05:00"}]})
        self.assertNotIn("pausen", self.tag())

    def test_herbstnacht_auf_der_achse(self):
        """Tag der Zeitumstellung (31.10.2027, deutsche Ortszeit erfunden): Leiste auf echten Minuten, Marken und Text in der Wanduhr."""
        from unittest import mock
        from tests.test_gegen_jahreswechsel_debug import deutsche_ortszeit
        p = mock.patch.object(stempel, "_ortszeit", deutsche_ortszeit)
        p.start()
        self.addCleanup(p.stop)
        herbst = date(2027, 10, 31)
        tag_speichern(self.db, {"datum": herbst.isoformat(), "art": "", "kommen": "07:00", "gehen": "15:00", "ort": "dst"})
        a = stempel.mit_eintraegen(self.db, bericht.woche(self.db, *herbst.isocalendar()[:2]), "hhmm", seite_tag=True)
        p_ = next(z for z in a["tage"] if z["datum"] == herbst.isoformat())["pausen"]
        self.assertEqual((p_["von"], p_["bis"], p_["marken"][:2]), (m("07:00"), m("21:00"), [[m("07:00"), "06"], [m("09:00"), "08"]]))
        self.assertEqual(p_["bloecke"][0]["stuecke"], [[m("08:00"), m("15:30"), "dst"], [m("15:30"), m("16:00"), "pflicht"]])
        self.assertIn("vom Eintrag 07:00–15:00 abgezogen", p_["text"])

    def test_andere_regel_keine_leiste(self):
        """Gespeichert mit anderer Pausenregel (z. B. per Synchronisieren übernommen): Die Leiste rechnete eine zweite, abweichende Pflichtpause neben den
        gespeicherten Stunden, darum keine Leiste. Mit der Regel des Speicherns bleibt sie (Prüfrunde 1, Befund 7)."""
        self.speichern(("ho", "06:00", "14:00", ""))
        self.assertIn("pausen", self.tag())
        konfig.setzen({"pausen": [[360, 45]]})
        self.addCleanup(konfig.zuruecksetzen)
        self.assertNotIn("pausen", self.tag())

    def test_laufende_uhr_zaehlt_mit(self):
        """Läuft die Uhr seit dem Tag, rechnet die Leiste wie „Gehen“ jetzt (live = gebucht)."""
        self.speichern(("ho", "06:00", "12:30", ""))
        stempel.start(self.db, "ho", um("12:50"))
        p = self.tag(um("15:00"))["pausen"]
        self.assertEqual((len(p["bloecke"]), p["luecken"]), (2, [[m("12:30"), m("12:50")]]))

    def test_nur_uhr_ohne_eintrag(self):
        """Morgens läuft nur die Uhr, am Tag ist nichts gespeichert: Die Leiste rechnet wie „Gehen“ jetzt (Prüfrunde 3, Befund 1)."""
        stempel.start(self.db, "ho", um("07:00"))
        p = self.tag(um("14:00"))["pausen"]
        self.assertEqual(p["bloecke"][0]["stuecke"], [[m("07:00"), m("13:30"), "ho"], [m("13:30"), m("14:00"), "pflicht"]])
        self.assertEqual(self.tag(um("07:00"))["pausen"]["bloecke"], [{"art": "ho", "stuecke": []}])   # Startminute: 0 Minuten, keine Fehler

    def test_uhr_seit_vortag_keine_leiste(self):
        stempel.start(self.db, "ho", um("07:00", date(2026, 12, 1)))
        self.assertNotIn("pausen", self.tag(um("08:00")))

    def test_gebuchte_zeit_ohne_eintraege_keine_leiste(self):
        """Homeoffice und Büro in einer Spanne (keine Einträge) und die Uhr läuft: Die Leiste ohne die gebuchte Zeit wäre falsch, darum keine."""
        self.db.tage_setzen([(TAG, 120, 120, "", "", 0, "", 0, m("06:00"), m("10:00"), 0)])
        stempel.start(self.db, "ho", um("10:30"))
        self.assertNotIn("pausen", self.tag(um("12:00")))


class HinweisDerUhr(unittest.TestCase):
    """GET /api/stempel trägt „pflichtpause“: je Stufe der Regel, ab wann abgezogen wird (echte Minuten ab Beginn der Uhr), Minuten und Abzug."""

    def setUp(self):
        """Frische Test-Datenbank, Pausenregel mit zwei Stufen."""
        self.db = frisch()
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})
        self.addCleanup(konfig.zuruecksetzen)

    def test_ohne_luecke_ab_sechs_stunden(self):
        stempel.start(self.db, "ho", um("07:00"))
        s = stempel.status(self.db, um("12:18"))
        self.assertEqual(s["pflichtpause"], [{"min": 360, "ab": 360, "pause": 30, "abzug": 30}, {"min": 540, "ab": 540, "pause": 45, "abzug": 45}])

    def test_luecke_schiebt_den_abzug(self):
        self.speichern_lauf()
        s = stempel.status(self.db, um("13:00"))
        self.assertEqual([(x["min"], x["abzug"]) for x in s["pflichtpause"]], [(m("12:20") - m("10:20"), 10), (m("15:00") - m("10:20"), 25)])

    def speichern_lauf(self):
        """06:00–10:00 gebucht, ab 10:20 läuft die Uhr (Lücke 20 Minuten)."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "06:00", "gehen": "10:00", "ort": "ho"})
        stempel.start(self.db, "ho", um("10:20"))

    def test_luecke_deckt_ganz(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "06:00", "gehen": "10:00", "ort": "ho"})
        stempel.start(self.db, "ho", um("10:40"))
        self.assertEqual([(x["min"], x["abzug"]) for x in stempel.status(self.db, um("12:00"))["pflichtpause"]], [(None, 0), (m("15:10") - m("10:40"), 5)])

    def test_nie_erreicht_kein_abzug(self):
        """Uhr ab 15:00: bis zum Ende der Regelarbeitszeit (20:00) wird keine Stufe erreicht, also weder Uhrzeit noch Abzug."""
        stempel.start(self.db, "ho", um("15:00"))
        self.assertEqual([(x["min"], x["abzug"]) for x in stempel.status(self.db, um("16:00"))["pflichtpause"]], [(None, 0), (None, 0)])

    def test_vor_kappzeit_ab_nichts(self):
        stempel.start(self.db, "ho", um("07:00", ALT))
        self.assertEqual(stempel.status(self.db, um("08:00", ALT))["pflichtpause"], [])


class HinweisInDerHerbstnacht(Uhr):
    """Schwelle in der doppelten Herbststunde (zweiter Durchlauf): Die Wanduhr ist dort nicht eindeutig, darum zählen echte Minuten ab Beginn."""

    def test_schwelle_im_zweiten_durchlauf(self):
        # 00:30 MESZ = 22:30 UTC; 180 echte Minuten später = 01:30 UTC = 02:30 MEZ (zweites Mal 02:30)
        konfig.setzen({"regelzeit_an": False, "pausen": [[180, 30]]})
        stempel.start(self.db, "ho", datetime(2027, 10, 31, 0, 30, tzinfo=MESZ))
        s = stempel.status(self.db, datetime(2027, 10, 31, 1, 0, tzinfo=MESZ))
        self.assertEqual([(x["min"], x["abzug"]) for x in s["pflichtpause"]], [(180, 30)])


LEISTE_JS = os.path.join(HIER, "..", "app", "web", "bausteine", "pausenleiste.js")
# Was pausenleiste.js aus grundlage.js, darstellung.js und stempeluhr.js braucht, als kleine Stellvertreter für node
STUBS = """const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
const pad = n => String(n).padStart(2, "0"); const hhmm = m => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`; const zeitText = hhmm;
let stempelDaten = null, sek = 0, frueher = false; const stempelSekunden = () => sek; const stempelFrueher = () => frueher; let ansageEl = null; const $ = () => ansageEl; const document = {querySelectorAll: () => []};
"""


def node(code: str):
    """Führt pausenleiste.js mit den Stellvertretern und code aus; Rückgabe: JSON-Ausgabe von code."""
    with open(LEISTE_JS, encoding="utf-8") as f:
        quelle = f.read()
    r = subprocess.run(["node", "-e", f"{STUBS}{quelle}\n{code}"], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class LeisteInDerOberflaeche(unittest.TestCase):
    """bausteine/pausenleiste.js zeichnet nur, was der Dienst liefert (keine zweite Rechnung im Browser)."""

    LEISTE = {"von": 360, "bis": 1200, "marken": [[360, "06"], [480, "08"], [1200, "20"]], "luecken": [[750, 795]],
              "bloecke": [{"art": "ho", "stuecke": [[360, 750, "ho"]]}, {"art": "dst", "stuecke": [[795, 870, "dst"], [870, 900, "pflicht"]]}],
              "text": "Lücke <b>00:45</b>"}

    def test_teile_und_text(self):
        html = node(f"console.log(JSON.stringify(pausenleisteHtml({json.dumps(self.LEISTE)})))")
        self.assertIn('class="pl-t luecke" data-stil="left:46.43%;width:5.36%"', html)
        self.assertIn('class="pl-t pflicht ds"', html)
        self.assertIn("Lücke &lt;b>00:45&lt;/b>", html)             # Text vom Dienst maskiert, Textalternative der Leiste
        self.assertIn('aria-hidden="true"', html)

    def test_legende_nennt_homeoffice(self):
        """Legende mit dem Begriff wie Karte Heute und Blatt („Homeoffice“, nicht „HO“)."""
        html = node(f"console.log(JSON.stringify(pausenleisteHtml({json.dumps(self.LEISTE)})))")
        self.assertIn('<i class="pl-t ho"></i>Homeoffice</li>', html)
        self.assertIn('<i class="pl-t luecke"></i>Lücke</li>', html)

    def test_ohne_leiste_leer(self):
        self.assertEqual(node("console.log(JSON.stringify([pausenleisteHtml(undefined), pausenleisteHtml({von: 5, bis: 5})]))"), ["", ""])

    def test_hinweis_der_uhr(self):
        """Vor der Schwelle: „noch …“; danach der Abzug; ohne Stufen nichts."""
        daten = {"laeuft": True, "start": "2026-12-02T07:00:00", "pflichtpause": [{"min": 360, "ab": 360, "pause": 30, "abzug": 30},
                                                                                    {"min": None, "ab": 540, "pause": 45, "abzug": 0}]}
        code = f"stempelDaten = {json.dumps(daten)}; const a = pflichtHinweisText(); sek = 6 * 3600; const b = pflichtHinweisText(); sek = 5 * 3600 + 18 * 60; const c = pflichtHinweisText();" \
               "stempelDaten = {laeuft: true, start: '2026-12-02T07:00:00', pflichtpause: []}; console.log(JSON.stringify([a, b, c, pflichtHinweisText()]))"
        self.assertEqual(node(code), ["Noch 06:00 bis zum Abzug von 30 min Pflichtpause", "30 min werden abgezogen, außer du machst Pause",
                                      "Noch 00:42 bis zum Abzug von 30 min Pflichtpause", ""])

    def test_hinweis_nennt_den_abzug_nicht_die_regel(self):
        """Lücke deckt einen Teil (test_luecke_deckt_ganz): genannt wird der Abzug, nach einer Stufe die Summe als „insgesamt“."""
        daten = {"laeuft": True, "start": "2026-12-02T10:40:00", "pflichtpause": [{"min": None, "ab": 360, "pause": 30, "abzug": 0},
                                                                                    {"min": 270, "ab": 540, "pause": 45, "abzug": 5}]}
        zwei = {"laeuft": True, "start": "2026-12-02T10:20:00", "pflichtpause": [{"min": 120, "ab": 360, "pause": 30, "abzug": 10},
                                                                                   {"min": 280, "ab": 540, "pause": 45, "abzug": 25}]}
        code = f"stempelDaten = {json.dumps(daten)}; const a = pflichtHinweisText(); stempelDaten = {json.dumps(zwei)}; sek = 3 * 3600;"                "console.log(JSON.stringify([a, pflichtHinweisText()]))"
        self.assertEqual(node(code), ["Noch 04:30 bis zum Abzug von 5 min Pflichtpause",
                                      "10 min werden abgezogen, außer du machst Pause · Noch 01:40 bis zum Abzug von insgesamt 25 min Pflichtpause"])

    def test_hinweis_in_der_herbstnacht(self):
        """Beginn 00:30 vor der Umstellung, Schwelle 180 echte Minuten später (02:30 im zweiten Durchlauf): Rest aus echten Minuten, nicht aus der Wanduhr."""
        daten = {"laeuft": True, "start": "2027-10-31T00:30:00", "pflichtpause": [{"min": 180, "ab": 180, "pause": 30, "abzug": 30}]}
        self.assertEqual(node(f"stempelDaten = {json.dumps(daten)}; sek = 170 * 60; console.log(JSON.stringify(pflichtHinweisText()))"),
                         "Noch 00:10 bis zum Abzug von 30 min Pflichtpause")

    def test_ansage_leer_nach_gehen(self):
        """Nach Gehen oder Stopp bleibt in der Statuszeile kein veralteter Satz stehen (Prüfrunde 3, Befund 5)."""
        code = "ansageEl = {textContent: '30 min werden abgezogen, außer du machst Pause'}; stempelDaten = {laeuft: false}; pflichtHinweisLaufend();"                "console.log(JSON.stringify(ansageEl.textContent))"
        self.assertEqual(node(code), "")

    def test_kein_hinweis_seit_frueherem_tag(self):
        """Läuft die Uhr seit einem früheren Tag („Gehen vergessen?“), ist keine Pause mehr möglich: kein Hinweis."""
        daten = {"laeuft": True, "start": "2026-12-01T07:00:00", "pflichtpause": [{"min": 360, "ab": 360, "pause": 30, "abzug": 30}]}
        code = f"stempelDaten = {json.dumps(daten)}; sek = 20 * 3600; frueher = true; console.log(JSON.stringify([pflichtHinweisText(), pflichtStand()]))"
        self.assertEqual(node(code), ["", None])


class HilfeZurLeiste(unittest.TestCase):
    """Die Hilfe „Pausen auf einen Blick“ nennt, welche Tage keine Leiste haben (pausen_aufschluesseln liefert dort None)."""

    def test_alte_tage_ohne_leiste(self):
        with open(os.path.join(HIER, "..", "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            zeile = next(z for z in f if z.lstrip().startswith("pausenleiste: {titel"))
        self.assertIn("Keine Leiste haben Tage nur mit Stunden ohne Uhrzeiten, Tage vor dem 26.11.2026 und Tage, die mit anderen Regeln gespeichert wurden.", zeile)

    def test_homeoffice_wie_die_legende(self):
        with open(os.path.join(HIER, "..", "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            zeile = next(z for z in f if z.lstrip().startswith("pausenleiste: {titel"))
        self.assertIn("eine Leiste den Tag über die Regelarbeitszeit: Homeoffice und Büro in ihren Farben,", zeile)


if __name__ == "__main__":
    unittest.main()
