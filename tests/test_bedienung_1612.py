# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Bedienung im Alltag (Prüfung 16.12.2026), Punkte 1, 4 und 13: Ort beim Kommen wie zuletzt gebucht, „Zu tun“ mit roten und gelben Einträgen direkt
unter der Karte Heute, Kommen ohne Verbindung erneut mit der Zeit des ersten Tipps. Nur erfundene Tage."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_bereiche import rechnen  # noqa: E402
from daten import demo, konfig, stempel  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
JETZT = datetime(2030, 3, 6, 7, 30)                     # Mittwoch, Uhr läuft nicht


def node(prog: str):
    """Wert der letzten Ausgabe von prog (JSON) in Node."""
    return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


class LetzterOrt(unittest.TestCase):
    """GET /api/stempel ohne laufende Uhr nennt den Ort des zuletzt gebuchten Eintrags (letzter_ort), damit Kommen ihn vorbelegt."""

    def setUp(self):
        """Leere Datenbank mit den Standardregeln."""
        konfig.zuruecksetzen()
        self.db = frisch()

    def tearDown(self):
        """Setzt die Konfiguration zurück."""
        konfig.zuruecksetzen()

    def ort(self, jetzt=JETZT) -> str:
        """Ort aus dem Status der Stempeluhr zum Zeitpunkt jetzt."""
        return stempel.status(self.db, jetzt)["letzter_ort"]

    def test_ohne_eintrag_leer(self):
        self.assertEqual(self.ort(), "")

    def test_letzter_tag_zaehlt(self):
        self.db.tag_setzen(date(2030, 3, 4), 0, 480, "", "")
        self.db.tag_setzen(date(2030, 3, 5), 480, 0, "", "")
        self.assertEqual(self.ort(), "ho")
        self.db.tag_setzen(date(2030, 3, 5), 0, 480, "", "")
        self.assertEqual(self.ort(), "dst")

    def test_tage_ohne_arbeit_und_kuenftige_zaehlen_nicht(self):
        self.db.tag_setzen(date(2030, 3, 4), 0, 480, "", "")
        self.db.tag_setzen(date(2030, 3, 5), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2030, 3, 9), 480, 0, "", "")       # Samstag danach, liegt in der Zukunft
        self.assertEqual(self.ort(), "dst")

    def test_jahreswechsel(self):
        self.db.tag_setzen(date(2029, 12, 31), 0, 300, "", "")
        self.assertEqual(self.ort(datetime(2030, 1, 2, 7, 0)), "dst")

    def test_schaltjahr(self):
        self.db.tag_setzen(date(2032, 2, 29), 0, 300, "", "")
        self.assertEqual(self.ort(datetime(2032, 3, 1, 7, 0)), "dst")

    def test_beide_orte_letzter_eintrag(self):
        """HO und Büro am selben Tag: der Ort des letzten Eintrags (Kommen–Gehen der Stempeluhr)."""
        tag = date(2030, 3, 5)
        stempel.start(self.db, "dst", datetime.combine(tag, datetime.min.time()).replace(hour=7))
        stempel.stop(self.db, datetime.combine(tag, datetime.min.time()).replace(hour=11))
        stempel.start(self.db, "ho", datetime.combine(tag, datetime.min.time()).replace(hour=12))
        stempel.stop(self.db, datetime.combine(tag, datetime.min.time()).replace(hour=15))
        self.assertEqual(self.ort(), "ho")

    def test_beide_orte_ohne_eintraege_buero(self):
        """Ohne gemerkte Einträge gilt ein Tag mit HO und Büro als Büro-Tag (Zählregel)."""
        self.db.tag_setzen(date(2030, 3, 5), 200, 200, "", "")
        self.assertEqual(self.ort(), "dst")

    def test_demo_nennt_einen_gebuchten_ort(self):
        """Die Demo bucht zufällig nach dem Profil; der vorbelegte Ort ist einer ihrer gebuchten Orte."""
        demo.befuellen(self.db, JETZT.date(), samen=7)
        self.assertIn(self.ort(), ("ho", "dst"))

    def test_gehen_meldet_den_eben_gebuchten_ort(self):
        """Die Antwort von „Gehen“ übernimmt die Oberfläche als Stand der Uhr: Das nächste Kommen ohne Neuladen hat den Ort schon."""
        stempel.start(self.db, "dst", JETZT)
        self.assertEqual(stempel.stop(self.db, JETZT.replace(hour=11))["letzter_ort"], "dst")

    def test_laufende_uhr_ohne_feld(self):
        stempel.start(self.db, "dst", JETZT)
        self.assertNotIn("letzter_ort", stempel.status(self.db, JETZT))


@MIT_NODE
class KommenOrt(unittest.TestCase):
    """Das Blatt der Stempeluhr belegt den Ort aus letzter_ort vor; Unbekanntes und Fehlendes: Homeoffice."""

    def ort(self, daten):
        """Ergebnis von kommenOrt(daten) aus stempeluhr.js, in Node ausgeführt."""
        js = lesen("stempeluhr.js")
        kopf = next(z for z in js.splitlines() if z.startswith("const kommenOrt ="))
        return node(f"{kopf}\nconsole.log(JSON.stringify(kommenOrt({json.dumps(daten)})));")

    def test_vorbelegung(self):
        self.assertEqual(self.ort({"laeuft": False, "letzter_ort": "dst"}), "dst")
        self.assertEqual(self.ort({"laeuft": False, "letzter_ort": "ho"}), "ho")
        self.assertEqual(self.ort({"laeuft": False, "letzter_ort": ""}), "ho")
        self.assertEqual(self.ort({"laeuft": False, "letzter_ort": "<b>"}), "ho")
        self.assertEqual(self.ort({"laeuft": False}), "ho")

    def test_blatt_nutzt_vorbelegung(self):
        rumpf = block(lesen("stempeluhr.js"), "async function stempelBlatt(")
        self.assertIn('artWahl("s-art", kommenOrt(d), ', rumpf)


@MIT_NODE
class ErneutVersuchen(unittest.TestCase):
    """Kommen ohne Verbindung: „Mit hh:mm erneut versuchen“ nimmt die Zeit des ersten Tipps, nur am selben Tag und nie in der Zukunft."""

    def zeit(self, tipp: str, jetzt: str) -> str:
        """Ergebnis von erneutZeit(tipp, jetzt) aus stempeluhr.js, in Node ausgeführt."""
        js = lesen("stempeluhr.js")
        teile = [next(z for z in js.splitlines() if z.startswith("const uhrzeitVon =")), block(js, "function erneutZeit(")]
        return node("const pad = n => String(n).padStart(2, '0');\n" + "\n".join(teile)
                    + f"\nconsole.log(JSON.stringify(erneutZeit(new Date({json.dumps(tipp)}), new Date({json.dumps(jetzt)}))));")

    def test_selber_tag(self):
        self.assertEqual(self.zeit("2030-03-06T06:47:30", "2030-03-06T06:52:00"), "06:47")

    def test_nach_mitternacht_nicht(self):
        self.assertEqual(self.zeit("2030-03-05T23:58:00", "2030-03-06T00:03:00"), "")

    def test_jahreswechsel_nicht(self):
        self.assertEqual(self.zeit("2029-12-31T23:59:00", "2030-01-01T00:01:00"), "")

    def test_zukunft_nicht(self):
        self.assertEqual(self.zeit("2030-03-06T07:10:00", "2030-03-06T07:00:00"), "")

    def test_kommen_bietet_nur_ohne_netz_an(self):
        rumpf = block(lesen("stempeluhr.js"), "async function kommenMit(")
        self.assertIn("erneutZeit(tipp) || jetztZeit()", rumpf)
        self.assertIn("if (e.ohneNetz) erneutAnbieten(art, tipp)", rumpf)
        anbieten = block(lesen("stempeluhr.js"), "function erneutAnbieten(")
        self.assertIn("gesperrt(", anbieten)
        self.assertIn("erneut versuchen", anbieten)


@MIT_NODE
class ZutunOben(unittest.TestCase):
    """Rote und gelbe Einträge stehen in einer Karte direkt unter Heute (#zutun), Hinweise bleiben am Platz der Karte."""
    ROT = {"id": "attest-fehlt", "stufe": "rot", "text": "Attest fehlt.", "knopf": "Krank", "ziel": "#/krank"}
    GELB = {"id": "tage-fehlen", "stufe": "gelb", "text": "3 Tage fehlen.", "knopf": "Monat", "ziel": "#/monat"}
    INFO = {"id": "admin-papierkorb", "stufe": "info", "text": "Papierkorb.", "knopf": "Verwalten", "ziel": "#/einstellungen/geraete"}

    def teilen(self, eintraege):
        """Ergebnis von zutunTeilen für die Einträge, in Node ausgeführt."""
        start = lesen("seiten/start.js")
        konst = next(z for z in start.splitlines() if z.startswith("const ZUTUN_DRINGEND"))
        return rechnen(f"zutunTeilen({json.dumps({'eintraege': eintraege})})", konst + "\n" + block(start, "function zutunTeilen("))

    def test_teilt_nach_stufe(self):
        t = self.teilen([self.INFO, self.ROT, self.GELB])
        self.assertEqual([e["id"] for e in t["dringend"]["eintraege"]], ["attest-fehlt", "tage-fehlen"])
        self.assertEqual([e["id"] for e in t["hinweise"]["eintraege"]], ["admin-papierkorb"])

    def test_nur_hinweise(self):
        t = self.teilen([self.INFO])
        self.assertEqual(t["dringend"]["eintraege"], [])

    def test_startseite_dringend_unter_heute(self):
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        ausgabe = rumpf[rumpf.rindex("return `"):]
        self.assertLess(ausgabe.index("${heuteOben}"), ausgabe.index("${zutunOben}"))
        self.assertLess(ausgabe.index("${zutunOben}"), ausgabe.index("${uebersichtReihe("))
        self.assertIn("zutunAn() ? zutunKarte(dringend) : \"\"", rumpf)
        self.assertIn("zutun: zutunKarte(hinweise, zutunOben ? ZUTUN_HINWEISE_ID : ZUTUN_ID)", rumpf)

    def test_wegnehmen_zaehlt_beide_karten(self):
        rumpf = block(lesen("seiten/start.js"), "function zutunWeg(")
        self.assertIn('querySelectorAll(".zutun li[data-zutun]")', rumpf)
        self.assertNotIn('$("#zutun").remove()', rumpf)


if __name__ == "__main__":
    unittest.main()
