# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Debugging 29.11.2026, Team Oberfläche2 (unabhängig vom Team geschrieben, nur Tests): Gehen-Meldung von Dienst und
Oberfläche gleich (auch mit Ende von Hand, Pause, 0 Minuten, Mitternacht), Schutz von POST /api/stempel (JSON-Kopf, Herkunft, Grenzen,
Fehler ohne Echo), Grenztexte im Gleitzeit-Verlauf über viele Kontostände, Startfehler ohne Technik, aria-invalid im Tag-Formular."""
import http.client
import json
import os
import re
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, node  # noqa: E402
from test_kern_routen import MitDienst, uhr_anhalten  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER  # noqa: E402
from test_ui_zeit import STUBS  # noqa: E402
from test_ui_zeit import node as node_zeit  # noqa: E402
from daten import konfig  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BOESE = "<img src=x onerror=alert(1)>"


class GehenTextDienst(unittest.TestCase):
    """routen_zeiten.AUSGEBUCHT: Grenzfälle der Uhrzeit und der gebuchten Dauer."""

    def test_mitternacht_und_null_minuten(self):
        t = routen_zeiten.AUSGEBUCHT.format(zeit=datetime(2027, 1, 1, 0, 0), gebucht="00:00")   # Jahreswechsel, 0 Minuten
        self.assertEqual(t, "Gehen um 00:00 Uhr gebucht · 00:00 Std.")

    def test_schaltjahr_spaeter_abend(self):
        t = routen_zeiten.AUSGEBUCHT.format(zeit=datetime(2028, 2, 29, 23, 59), gebucht="12:34")
        self.assertEqual(t, "Gehen um 23:59 Uhr gebucht · 12:34 Std.")

    def test_kein_alter_text_mehr(self):
        self.assertNotIn("Ausgebucht", routen_zeiten.AUSGEBUCHT)


@MIT_NODE
class GehenTextOberflaeche(unittest.TestCase):
    """stempeluhr.gehenText: gleiche Form wie „Kommen um … Uhr gebucht“."""

    def test_null_minuten_ohne_pause(self):
        self.assertEqual(node("gehenText({ende: '2026-11-29T08:00:00', gebucht: '00:00', pause_min: 0})"), "Gehen um 08:00 Uhr gebucht · 00:00 Std.")

    def test_mit_pause_endet_mit_einem_punkt(self):
        t = node("gehenText({ende: '2026-11-29T23:59:00', gebucht: '10:00', pause_min: 45})")
        self.assertEqual(t, "Gehen um 23:59 Uhr gebucht · 10:00 Std. (Pause 00:45).")
        self.assertNotIn("..", t)


class GehenUeberHttp(MitDienst):
    """POST /api/stempel „stop“ über HTTP: Text der Rückgängig-Leiste vom Dienst und Schutz der Route."""

    def setUp(self):
        """Hält die Uhr an und schaltet die Regelarbeitszeit aus, damit Stempeln kurz nach Mitternacht nicht in der Zukunft oder in der
        Kappzeit liegt."""
        super().setUp()
        uhr_anhalten(self)                                # feste Uhr: 00:00–00:09 sonst kurz nach Mitternacht in der Zukunft
        konfig.setzen({"regelzeit_an": False})            # 00:00–00:01 läge sonst vor der Regelarbeitszeit (Kappzeit)
        self.addCleanup(konfig.zuruecksetzen)

    def roh(self, daten, kopf: dict) -> tuple:
        """Anfrage mit frei gewählten Köpfen; Rückgabe (Status, Text der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("POST", "/api/stempel", body=json.dumps(daten).encode(), headers=kopf)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def starten(self):
        """Startet die Stempeluhr im HO um 00:00."""
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})

    def test_ende_von_hand_steht_im_text(self):
        """„Gehen um … Uhr gebucht“ nennt die gebuchte Gehen-Zeit (wie die Oberfläche mit angaben.ende), nicht die Uhrzeit des Absendens."""
        self.starten()
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 0})
        self.assertEqual(r["rueckgaengig"]["text"], "Gehen um 00:01 Uhr gebucht · 00:01 Std.")

    @MIT_NODE
    def test_dienst_und_oberflaeche_gleich(self):
        """Entscheidung 7a „überall gleich“: derselbe Text im Dienst (Rückgängig-Text) und in der Oberfläche (gehenText) für dieselbe Buchung."""
        self.starten()
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 0})
        oberflaeche = node(f"gehenText({json.dumps({'ende': r['ende'], 'gebucht': r['gebucht'], 'pause_min': r['pause_min']})})")
        self.assertEqual(r["rueckgaengig"]["text"], oberflaeche)

    def test_ohne_json_kopf_abgelehnt_uhr_laeuft_weiter(self):
        self.starten()
        status, _ = self.roh({"aktion": "stop", "ende": "00:01", "pause": 0}, {"Content-Type": "text/plain"})
        self.assertGreaterEqual(status, 400)
        self.assertTrue(self.db.stempel_lesen())

    def test_fremde_herkunft_abgelehnt(self):
        self.starten()
        status, _ = self.roh({"aktion": "stop", "ende": "00:01", "pause": 0},
                             {"Content-Type": "application/json", "Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        self.assertTrue(self.db.stempel_lesen())

    def test_ende_ungueltig_ohne_echo(self):
        self.starten()
        status, text = self.js("POST", "/api/stempel", {"aktion": "stop", "ende": BOESE, "pause": 0})
        self.assertEqual(status, 400)
        self.assertNotIn(BOESE, json.dumps(text, ensure_ascii=False))
        self.assertNotIn("Traceback", json.dumps(text))

    def test_pause_negativ_abgelehnt(self):
        self.starten()
        status, _ = self.js("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": -1})
        self.assertEqual(status, 400)
        self.assertTrue(self.db.stempel_lesen())

    def test_pause_laenger_als_spanne_abgelehnt(self):
        self.starten()
        status, _ = self.js("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 2})
        self.assertEqual(status, 400)


@MIT_NODE
class GrenzTexteVerlauf(unittest.TestCase):
    """gzBildSvg: die Texte „Grenze +…“ und „Grenze −…“ überdecken sich bei keinem Kontostand und bleiben im Bild."""

    def bild(self, saldo, plus=2400, minus=2400, breite=480):
        """Rendert das Gleitzeit-Bild mit dem Saldo und den Grenzen und liefert (SVG, Schriftgröße, Höhe)."""
        v = {"jahr": 2026, "punkte": [{"datum": "2026-06-01", "saldo_min": 0}, {"datum": "2026-11-29", "saldo_min": saldo}],
             "plus_min": plus, "minus_min": minus}
        return node_zeit("bausteine/gleitzeit_verlauf.js", f"[gzBildSvg({json.dumps(v)}, {breite}), GZ_SCHRIFT, GZ_HOEHE]",
                         vorher=STUBS + ZEIT_HELFER)

    def ys(self, svg):
        """Liefert die y-Werte der Grenz-Texte im SVG."""
        return [float(y) for y in re.findall(r'<text class="grenze-(?:text|pfeil)" x="[\d.]+" y="(-?[\d.]+)"', svg)]

    def test_viele_kontostaende_ohne_ueberdecken(self):
        for saldo in (0, -600, -2400, -6000, -12000, -30000, -60000, -600000, 600000, 60000):
            with self.subTest(saldo=saldo):
                svg, schrift, hoehe = self.bild(saldo)
                oben, unten = self.ys(svg)
                self.assertGreaterEqual(unten - oben, schrift)
                self.assertTrue(schrift <= oben and unten <= hoehe, (oben, unten))   # kein Text abgeschnitten

    def test_handybreite(self):
        svg, schrift, _ = self.bild(-60000, breite=360)
        oben, unten = self.ys(svg)
        self.assertGreaterEqual(unten - oben, schrift)

    def test_nur_eine_grenze_ein_text(self):
        svg, _, _ = self.bild(-60000, minus=0)
        self.assertEqual(len(self.ys(svg)), 1)


class StartFehlerTafel(unittest.TestCase):
    """mobil/web/start.js: keine Meldung der Starttafel enthält Technik (Fehlertext, Stack)."""

    def test_keine_halt_meldung_mit_fehlertext(self):
        with open(os.path.join(WURZEL, "mobil", "web", "start.js"), encoding="utf-8") as f:
            js = f.read()
        aufrufe = re.findall(r"halt\(([^;]*)", js)
        self.assertTrue(aufrufe)
        for a in aufrufe:
            self.assertNotRegex(a, r"\be\.message|\.stack|String\(e\)|\+ ?e\b", a)

    def test_tafel_setzt_nur_text(self):
        with open(os.path.join(WURZEL, "mobil", "web", "start.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn('querySelector("#start-text").textContent = t', js)


class TagFormularGehenFehler(unittest.TestCase):
    """tagblatt.js: Fehlermarke am Feld „Gehen“ nur, solange der Hinweis den Fehler zeigt."""

    def test_jeder_fehlerweg_setzt_marke_und_jede_rechnung_hebt_sie_auf(self):
        rechnen = block(lesen("bausteine/tagblatt.js"), "const kgRechnen =")
        zeilen = [z for z in rechnen.splitlines() if "muss nach „Kommen“ liegen" in z]
        self.assertTrue(zeilen)
        for z in zeilen:
            self.assertIn("gehenUngueltig(true)", z)
        self.assertLess(rechnen.index("gehenUngueltig(false)"), rechnen.index("return"))

    def test_hinweis_bleibt_ansagbar(self):
        """aria-describedby zeigt auf #e-kg; der Hinweis muss also mit dieser ID im Formular stehen."""
        self.assertIn('id="e-kg"', lesen("bausteine/tagblatt.js"))


class UeberDieAppBeschriftung(unittest.TestCase):
    """Prüft, dass jede Zeile unter „Über die App“ einen eigenen Namen trägt und keine „Version“ heißt."""
    def test_zeilen_eindeutig(self):
        k = block(lesen("seiten/einstellungen_ueber.js"), "async function einstUeber(")
        namen = re.findall(r"<span>([^<]+)</span>", k)
        self.assertEqual(len(namen), len(set(namen)), namen)
        self.assertNotIn("Version", [n.strip() for n in namen])


class GehenInDerselbenMinute(MitDienst):
    """Abnahme 30.11.2026: Kommen und Gehen in derselben Minute buchen nichts (kein Tag). Die Meldung sagt das, statt „gebucht · 00:00 Std.“,
    im Dienst (Rückgängig-Text) und in der Oberfläche (gehenText) gleich, auch mit dem Knopf „Pause“."""

    def setUp(self):
        """Hält die Uhr an und schaltet die Regelarbeitszeit aus, damit Stempeln um 00:00 nicht in der Zukunft oder in der Kappzeit
        liegt."""
        super().setUp()
        uhr_anhalten(self)                                # feste Uhr: 00:00–00:02 sonst kurz nach Mitternacht in der Zukunft
        konfig.setzen({"regelzeit_an": False})            # 00:00 läge sonst vor der Regelarbeitszeit (Kappzeit)
        self.addCleanup(konfig.zuruecksetzen)

    starten = GehenUeberHttp.starten

    def test_dienst_meldet_nichts_gebucht_und_kein_tag(self):
        self.starten()
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:00", "pause": 0})
        self.assertTrue(r["leer"])
        self.assertEqual(r["rueckgaengig"]["text"], routen_zeiten.NICHTS_GEBUCHT)
        self.assertEqual(routen_zeiten.NICHTS_GEBUCHT, "Nichts gebucht: Kommen und Gehen in derselben Minute.")
        self.assertEqual(self.db.tage_alle(), [])
        self.assertTrue(self.gut("GET", "/api/demo")["leer"])

    def test_tag_mit_eintrag_bekommt_keinen_leeren_eintrag(self):
        """Ein Tag mit Eintrag bleibt, wie er war: kein Eintrag von 00:02 bis 00:02, sonst stimmte „Nichts gebucht“ nicht."""
        from daten import stempel
        self.starten()
        self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 0})
        vorher = stempel.eintraege(self.db, self.db.tage_alle()[0])
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:02"})
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:02", "pause": 0})
        self.assertEqual(r["rueckgaengig"]["text"], routen_zeiten.NICHTS_GEBUCHT)
        self.assertEqual(stempel.eintraege(self.db, self.db.tage_alle()[0]), vorher)
        self.assertFalse(self.db.stempel_lesen())

    def test_eine_minute_ist_nicht_leer(self):
        self.starten()
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 0})
        self.assertFalse(r["leer"])

    @MIT_NODE
    def test_oberflaeche_gleich_auch_als_pause(self):
        self.starten()
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:00", "pause": 0})
        antwort = json.dumps({k: r[k] for k in ("ende", "gebucht", "pause_min", "leer")})
        self.assertEqual(node(f"gehenText({antwort})"), r["rueckgaengig"]["text"])
        self.assertEqual(node(f"gehenText({antwort}, STEMPEL_PAUSE)"), routen_zeiten.gehen_text(r, True))
        self.assertEqual(routen_zeiten.gehen_text(r, True), routen_zeiten.NICHTS_GEBUCHT)


if __name__ == "__main__":
    unittest.main()
