# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""„Gehen vergessen?“ als eigenes Modul (ab Werk an) und „Später“ für die ganze Uhr: Nach „Später“ fragt die App für diese Uhr nicht mehr
(auch nicht um 10:00), der Hinweis steht unter „Zu tun“ ab der eingestellten Dauer und verschwindet nach Gehen. Modul aus: keine Frage,
keine Android-Erinnerung, kein Eintrag „stempel-offen“; gespeicherte Werte (gehen_hinweis_min) bleiben."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from daten import konfig  # noqa: E402
from kern import zutun  # noqa: E402
from tests.test_webapp import js_auszug, lesen  # noqa: E402
from tests.test_zutun import frisch  # noqa: E402

MODUL = "gehen_vergessen"
DAUER_S = 595 * 60                                   # ab Werk 09:55
WEITERGABE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "WEITERGABE.md")


class Modul(unittest.TestCase):
    """Modul in der Liste, ab Werk an, aus alten Daten (ohne den Namen) an, von einem älteren Gerät (unbekannter Name) still übergangen."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_ab_werk_an(self):
        self.assertIn(MODUL, konfig.MODULE)
        self.assertNotIn(MODUL, konfig.STANDARD["module_aus"])

    def test_alte_liste_ohne_namen_heisst_an(self):
        self.assertNotIn(MODUL, konfig.pruefen({"module_aus": ["krank"]}, gespeichert=True)["module_aus"])

    def test_abschalten_behaelt_dauer(self):
        konfig.aendern({konfig.GEHEN_HINWEIS_MIN: 120, "module_aus": [MODUL]}, "rueckwirkend")
        self.assertEqual(konfig.CFG[konfig.GEHEN_HINWEIS_MIN], 120)
        self.assertIn(MODUL, konfig.CFG["module_aus"])

    def test_schalter_gruppe_und_css(self):
        self.assertIn(f'"stempel", "{MODUL}"', webtext.lesen("seiten/einstellungen_module.js"))
        self.assertIn(f'body[data-ohne~="{MODUL}"] [data-modul="{MODUL}"]', webtext.lesen("grundlage.css"))

    def test_felder_der_arbeitszeit_haengen_am_modul(self):
        js = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        a = js.index(f'data-modul="{MODUL}"')
        self.assertLess(a, js.index('id="r-gh"'))
        self.assertLess(a, js.index('id="r-gm"'))


class ZuTun(unittest.TestCase):
    """Eintrag „stempel-offen“: ab der eingestellten Dauer (ab Werk 09:55, nicht mehr fest 10 Stunden), seit einem früheren Tag immer;
    weg nach Gehen und mit Modul aus."""

    def setUp(self):
        """Frische Datenbank, Werkszustand der Regeln."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)

    def offen(self, heute):
        """Einträge „stempel-offen“ zu heute."""
        return [e for e in zutun.eintraege(self.db, heute, {}) if e["id"] == "stempel-offen"]

    def test_ab_werk_nach_0955(self):
        self.db.stempel_setzen("ho", datetime(2031, 6, 18, 7, 30))
        self.assertEqual(self.offen(datetime(2031, 6, 18, 17, 25)), [])            # genau 09:55: noch nicht
        self.assertTrue(self.offen(datetime(2031, 6, 18, 17, 26)))

    def test_eingestellte_dauer(self):
        konfig.aendern({konfig.GEHEN_HINWEIS_MIN: 120}, "rueckwirkend")
        self.db.stempel_setzen("ho", datetime(2031, 6, 18, 7, 30))
        self.assertEqual(self.offen(datetime(2031, 6, 18, 9, 30)), [])
        self.assertTrue(self.offen(datetime(2031, 6, 18, 9, 31)))

    def test_ueber_zehn_stunden_eingestellt(self):
        konfig.aendern({konfig.GEHEN_HINWEIS_MIN: 720}, "rueckwirkend")
        self.db.stempel_setzen("ho", datetime(2031, 6, 18, 7, 0))
        self.assertEqual(self.offen(datetime(2031, 6, 18, 18, 0)), [])              # 11 Stunden: unter 12
        self.assertTrue(self.offen(datetime(2031, 6, 18, 19, 1)))

    def test_weg_nach_gehen(self):
        self.db.stempel_setzen("ho", datetime(2031, 6, 18, 7, 30))
        self.assertTrue(self.offen(datetime(2031, 6, 18, 18, 0)))
        self.db.stempel_loeschen()
        self.assertEqual(self.offen(datetime(2031, 6, 18, 18, 0)), [])

    def test_modul_aus_auch_seit_gestern(self):
        self.db.stempel_setzen("ho", datetime(2031, 12, 31, 8, 0))                  # über Silvester
        self.assertTrue(self.offen(datetime(2032, 1, 1, 9, 0)))
        konfig.aendern({"module_aus": [MODUL]}, "rueckwirkend")
        self.assertEqual(self.offen(datetime(2032, 1, 1, 9, 0)), [])
        self.assertEqual(self.offen(date(2032, 1, 1)), [])


ATTRAPPEN = """let gehenGefragt = "", blaetter = 0, offen = false, sek = 0, gezeigt = 0;
const speicher_ = {}, sitzung = {l: k => speicher_[k] || "", s: (k, v) => { speicher_[k] = v; }};
const AUS = __AUS__, modulAn = n => !AUS.includes(n), KONFIG = {};
const stempelDaten = {laeuft: true, start: "2026-12-24T07:30:00"};
const STEMPEL_VERGESSEN_S = 36000, gehenGrenzeS = () => __DAUER__, stempelSekunden = () => sek, gehenVergessen = () => sek > gehenGrenzeS();
const $ = () => null, hashTeile = () => ["", "start"], DEMO = {}, blattOffen = () => offen, gehenSoll = async () => 480, pauseOffenPruefen = () => {};
const gehenVergessenBlatt = () => { blaetter++; offen = true; }, blattZu = () => { offen = false; };
const seitenName = () => "start", zeigen = () => { gezeigt++; }, zutunZahlLaden = () => {};"""


def fragen(schritte, aus=(), dauer_s=DAUER_S) -> dict:
    """Führt gehenVergessenPruefen aus stempeluhr.js in node aus. schritte: [[Sekunden der Uhr, "spaeter" | "zu" | ""], ...]: je Schritt eine Prüfung,
    danach „Später“ oder Schließen des Blatts. Rückgabe: {"blaetter": [Zahl nach jedem Schritt], "gezeigt": Zahl der Neuzeichnungen}."""
    js = lesen("app.js")
    teile = [js_auszug(js, n) for n in ("GEHEN_SPAETER", "MODUL_GEHEN", "gehenStufe", "gehenSchluessel", "gehenVergessenPruefen", "gehenSpaeter")]
    prog = "\n".join([ATTRAPPEN.replace("__AUS__", json.dumps(list(aus))).replace("__DAUER__", str(dauer_s)), *teile, f"""(async () => {{ const n = [];
for (const [s, danach] of {json.dumps(schritte)}) {{ sek = s; await gehenVergessenPruefen(); n.push(blaetter);
  if (offen && danach === "spaeter") gehenSpaeter(); else if (danach === "zu") blattZu(); }}
console.log(JSON.stringify({{blaetter: n, gezeigt}})); }})();"""])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SpaeterGiltFuerDieUhr(unittest.TestCase):
    """„Später“ bei der ersten Frage (09:55) schaltet auch die letzte um 10:00 ab; ohne „Später“ (Blatt nur geschlossen) fragt sie um 10:00 noch einmal."""

    def test_spaeter_bei_0955_keine_frage_um_1000(self):
        self.assertEqual(fragen([[DAUER_S + 60, "spaeter"], [36001, ""], [40000, ""]])["blaetter"], [1, 1, 1])

    def test_ohne_spaeter_letzte_frage_um_1000(self):
        self.assertEqual(fragen([[DAUER_S + 60, "zu"], [DAUER_S + 120, "zu"], [36001, "zu"]])["blaetter"], [1, 1, 2])

    def test_spaeter_zeichnet_zu_tun_neu(self):
        self.assertEqual(fragen([[DAUER_S + 60, "spaeter"]])["gezeigt"], 1)

    def test_null_minuten_vor_der_dauer_keine_frage(self):
        self.assertEqual(fragen([[0, ""], [DAUER_S, ""]])["blaetter"], [0, 0])

    def test_modul_aus_keine_frage(self):
        self.assertEqual(fragen([[DAUER_S + 60, ""], [36001, ""], [90000, ""]], aus=[MODUL])["blaetter"], [0, 0, 0])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class AndroidUndHilfe(unittest.TestCase):
    """Modul aus: die Android-Hülle löscht die Erinnerung (0), die Hilfe lässt die Abschnitte zur Frage weg."""

    def test_android_erinnerung_aus(self):
        from test_gehen_erinnerung_android import heute_laufend, melden
        self.assertEqual(melden("2026-12-01", heute_laufend("2026-12-01"), module_aus=(MODUL,))["aufrufe"], [0])
        self.assertEqual(melden("2026-12-01", heute_laufend("2026-12-01"))["aufrufe"], ["2026-12-01 20:01"])

    def test_hilfe_ohne_frage(self):
        from test_hilfe import hilfe
        self.assertIn("gehen_vergessen", hilfe()["schluessel"])
        aus = hilfe(konfig={"module_aus": [MODUL]}, plattform="android")["schluessel"]
        self.assertEqual([k for k in ("gehen_vergessen", "gehen_meldung") if k in aus], [])


class SpaeterNachRegelzeit(unittest.TestCase):
    """Kam die Frage nur durch das Ende der Regelarbeitszeit (Uhr kürzer als die Dauer), meldet „Zu tun“ nach „Später“ erst ab der Dauer
    oder ab Mitternacht; die Texte sagen das so (nicht „nur unter Zu tun“)."""

    def setUp(self):
        """Frische Datenbank, Werkszustand der Regeln."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)

    def test_zu_tun_erst_ab_mitternacht(self):
        self.db.stempel_setzen("ho", datetime(2031, 6, 18, 15, 0))
        offen = lambda heute: [e for e in zutun.eintraege(self.db, heute, {}) if e["id"] == "stempel-offen"]   # noqa: E731
        self.assertEqual(offen(datetime(2031, 6, 18, 20, 30)), [])                  # nach 20:00, aber erst 05:30 Stunden
        self.assertTrue(offen(datetime(2031, 6, 19, 0, 0)))

    def test_texte_nennen_dauer_und_mitternacht(self):
        js = lesen("app.js")
        for name in ("gehen_vergessen: {titel", 'label for="r-gm"'):
            a = js.index(name)
            satz = js[a:js.index("</p>", js.index("Später", a))]
            self.assertIn("Mitternacht", satz, name)
            self.assertNotIn("nur unter", satz, name)


class ModulAusErinnerung(unittest.TestCase):
    """Modul aus (von Hand oder per Sync): die Seite meldet der Android-Hülle sofort 0, die Hülle zeigt die Erinnerung nicht mehr."""

    def test_schalter_meldet_der_huelle(self):
        js = lesen("app.js")
        self.assertIn("navAnpassen();", js_auszug(js, "modulSchalten"))
        self.assertIn("stempelAnzeige();", js_auszug(js, "navAnpassen"))
        self.assertIn("erinnerungMelden();", js_auszug(js, "stempelAnzeige"))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_sync_holt_regeln_auch_ohne_neuzeichnen(self):
        for seite, eingabe, erwartet in (("export", False, {"nav": 1, "zeigen": 0}), ("start", True, {"nav": 1, "zeigen": 0}),
                                         ("start", False, {"nav": 0, "zeigen": 1})):
            prog = f"""let KONFIG = {{module_aus: []}}; const r = {{nav: 0, zeigen: 0, aus: []}};
const seitenCacheLeeren = () => {{}}, seitenName = () => "{seite}", eingabeOffen = () => {json.dumps(eingabe)}, neuerStandHinweis = () => {{}}, planBlattNachziehen = () => {{}};
const api = async () => ({{werte: {{module_aus: ["{MODUL}"]}}}}), navAnpassen = () => {{ r.nav++; r.aus = KONFIG.module_aus; }}, zeigen = () => {{ r.zeigen++; }};
{js_auszug(lesen("app.js"), "regelnHolen")}
{js_auszug(lesen("app.js"), "neuZeichnen")}
neuZeichnen(); setTimeout(() => console.log(JSON.stringify(r)), 20);"""
            lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            r = json.loads(lauf.stdout)
            self.assertEqual({"nav": r["nav"], "zeigen": r["zeigen"]}, erwartet, seite)
            if r["nav"]:
                self.assertEqual(r["aus"], [MODUL], seite)

    def test_huelle_erinnert_nicht_mit_modul_aus(self):
        import importlib.util
        import tempfile
        from daten.db import Db
        from test_sicherheit_android import HAUPT
        spec = importlib.util.spec_from_file_location("handy_start_gehen_modul", os.path.join(HAUPT, "python", "handy_start.py"))
        hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        self.addCleanup(konfig.zuruecksetzen)
        with tempfile.TemporaryDirectory() as ordner:
            db = Db(os.path.join(ordner, "z.db"))
            hs._zustand["db"] = db
            db.stempel_setzen("ho", datetime(2026, 12, 1, 7, 30))
            self.assertTrue(hs.uhr_laeuft())
            konfig.aendern({"module_aus": [MODUL]}, "rueckwirkend")
            self.assertFalse(hs.uhr_laeuft())
            self.assertFalse(hs.vor_erinnerung(ordner, "", "", "", None))          # Dienst läuft: zählt sein Stand

    def test_kalter_prozess_mit_modul_aus(self):
        import importlib.util
        import tempfile
        import server
        from test_sicherheit_android import HAUPT
        spec = importlib.util.spec_from_file_location("handy_start_gehen_kalt", os.path.join(HAUPT, "python", "handy_start.py"))
        hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        self.addCleanup(konfig.zuruecksetzen)
        for k in ("HO_PLATTFORM", "HO_DATEN", "HO_WEB", "HO_GERAET"):
            self.addCleanup(os.environ.pop, k, None)
        with tempfile.TemporaryDirectory() as ordner:
            daten = os.path.join(ordner, "daten")
            _, db = server.handler_erstellen(daten)
            db.stempel_setzen("ho", datetime(2026, 12, 1, 7, 30))
            konfig.aendern({"module_aus": [MODUL]}, "rueckwirkend")              # wie per Sync übernommen und gespeichert
            konfig.speichern(db)
            self.assertFalse(hs.vor_erinnerung(daten, "", "", "", None))
            with hs._start_sperre:                                                  # der Faden ist fertig, bevor der Ordner verschwindet
                pass


class TexteZumModul(unittest.TestCase):
    """Modul-Schalter in Android-Hilfe, Hinweis „über Mitternacht“ und Modulliste der WEITERGABE."""

    def test_android_hilfe_nennt_modul(self):
        js = lesen("app.js")
        a = js.index("gehen_meldung: {titel")
        self.assertIn("{weg_einstellungen_module}", js[a:js.index("\n", a)])

    def test_mitternacht_hinweis_nennt_frage(self):
        js = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        a = js.index("Läuft die Uhr ohne Haken über 0 Uhr")
        self.assertIn(f'data-modul="{MODUL}"', js[a:js.index("</p>", a)])

    @unittest.skipUnless(os.path.exists(WEITERGABE), "WEITERGABE.md fehlt (Quelltext-Kopie)")
    def test_weitergabe_modulliste(self):
        with open(WEITERGABE, encoding="utf-8") as f:
            zeile = next(z for z in f if z.strip().startswith("- Weitere Module:"))
        self.assertIn("Gehen vergessen?", zeile)


if __name__ == "__main__":
    unittest.main()
