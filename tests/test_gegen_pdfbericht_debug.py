# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (unabhängig vom Team) zu Debugging 29.11.2026, pdfbericht: Krank im Dienst und ein Arbeitsort im Monats-PDF,
Gehen vergessen nach der Regelarbeitszeit (Grenzen, Mitternacht, 0 Minuten), Urlaubsvorschau „bleiben“ (Schaltjahr, Jahreswechsel,
Teilzeit-Urlaubstage, 0 Tage, Arten ohne Urlaubsstand, gespeicherte ungültige Regel)."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date

from ausgabe import dokument
from daten import demo, konfig
from daten.db import Db
from kern import bericht, planung, regeln
import pruefdaten
from tests.test_webapp import js_auszug, lesen

HEUTE = date(2026, 11, 29)


def kennzahlen_liste(bl) -> list:
    """Zeilen der Tabelle „Kennzahl/Wert“ in Reihenfolge."""
    return [tuple(z) for z in next(b[2] for b in bl if b[0] == "t" and b[1][0] == "Kennzahl")]


class MonatsPdfGegen(unittest.TestCase):
    """Monats-PDF: Krank im Dienst steht direkt unter der Ist-Zeit, in jedem Zeitformat und auch mit nur einem Arbeitsort."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine Datenbank mit dem Prüfdatensatz an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.a = Db(os.path.join(ordner.name, "a.db"))
        pruefdaten.befuellen(self.a)
        self.d = Db(os.path.join(ordner.name, "d.db"))
        demo.befuellen(self.d, HEUTE, "gegen-pdfbericht")

    def test_krank_im_dienst_direkt_unter_ist_zeit(self):
        namen = [k for k, _ in kennzahlen_liste(dokument.monat_dokument(self.a, 2023, 2))]
        self.assertEqual(namen[namen.index("Ist-Zeit") + 1], dokument.KRANK_IM_DIENST_AUFGEFUELLT)

    def test_krank_im_dienst_im_dezimalformat_wie_die_seite(self):
        k = dict(kennzahlen_liste(dokument.monat_dokument(self.a, 2023, 2, "dezimal")))
        self.assertEqual(k[dokument.KRANK_IM_DIENST_AUFGEFUELLT], bericht.monat(self.a, 2023, 2, "dezimal")["text"]["aufgefuellt"])

    def test_ein_arbeitsort_behaelt_krank_im_dienst(self):
        konfig.setzen({"ho_modus": dokument.EIN_ORT[0]})
        k = dict(kennzahlen_liste(dokument.monat_dokument(self.a, 2023, 2)))
        self.assertIn(dokument.KRANK_IM_DIENST_AUFGEFUELLT, k)
        self.assertNotIn("HO-Quote", k)

    def test_ein_arbeitsort_behaelt_abwesenheiten(self):
        """Urlaub, Gleittage und Krank stehen weiter da, wenn sie zutreffen."""
        for m in range(1, 13):
            s = bericht.monat(self.a, 2023, m)["summe"]
            if s["urlaub"]:
                break
        else:
            self.skipTest("kein Urlaubsmonat im Prüfdatensatz")
        konfig.setzen({"ho_modus": dokument.EIN_ORT[0]})
        self.assertIn("Erholungsurlaub", dict(kennzahlen_liste(dokument.monat_dokument(self.a, 2023, m))))

    def test_jahreswechsel_dezember_und_januar(self):
        for j, m in ((2023, 12), (2024, 1)):
            with self.subTest(jahr=j, monat=m):
                k = dict(kennzahlen_liste(dokument.monat_dokument(self.a, j, m)))
                self.assertEqual(k["Ist-Zeit"], bericht.monat(self.a, j, m)["text"]["ist"])

    def test_schaltjahr_februar(self):
        k = dict(kennzahlen_liste(dokument.monat_dokument(self.a, 2024, 2)))
        self.assertEqual(k["Ist-Zeit"], bericht.monat(self.a, 2024, 2)["text"]["ist"])

    def test_monat_ohne_tage_ohne_krank_im_dienst(self):
        """0 Minuten: leerer Monat ohne Zeile Krank im Dienst, PDF wird trotzdem gebaut."""
        self.assertNotIn(dokument.KRANK_IM_DIENST_AUFGEFUELLT, dict(kennzahlen_liste(dokument.monat_dokument(self.a, 2030, 6))))
        self.assertTrue(dokument.monat_pdf(self.a, 2030, 6).startswith(b"%PDF"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GehenNachRegelzeitGegen(unittest.TestCase):
    """nachRegelzeit: Ende einschließlich, Sekunden abgeschnitten, über Mitternacht, Regelzeit bis 24:00, keine laufende Uhr."""
    JETZT_MS = 1_800_000_000_000

    def lauf(self, aufruf, start_text, sekunden, konfig_js="{}", laeuft=True):
        """Führt aufruf mit node aus (Funktionen aus app.js, Uhr mit Beginn heute). Rückgabe: Wert des Aufrufs."""
        teile = [js_auszug(lesen("app.js"), n) for n in ("pad", "iso", "minuten", "KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "STEMPEL_VERGESSEN_S", "GEHEN_HINWEIS_VORGABE_MIN", "gehenGrenzeS", "gehenStufe", "gehenSchluessel", "stempelFrueher", "beginnKuenftig", "zeitHeuteIso",
                                                          "stempelSekunden", "nachRegelzeit", "gehenVergessen")]
        prog = "\n".join([f"Date.now = () => {self.JETZT_MS};", "const heute = new Date();", "const wanduhr = (jetzt = new Date()) => jetzt;", f"let KONFIG = {konfig_js};", *teile,
                          f"""const h = new Date();
let stempelDaten = {{laeuft: {str(laeuft).lower()}, art: "ho", start_text: "{start_text}", start_datum: iso(h.getFullYear(), h.getMonth() + 1, h.getDate()), sekunden: {sekunden}, t0: {self.JETZT_MS}}};
console.log(JSON.stringify({aufruf}));"""])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    def test_sekunden_der_letzten_minute_zaehlen_nicht(self):
        self.assertFalse(self.lauf("nachRegelzeit()", "19:59", 119))     # 20:00:59, Minute 20:00 gehört noch dazu
        self.assertTrue(self.lauf("nachRegelzeit()", "19:59", 120))      # 20:01

    def test_null_minuten_genau_am_ende(self):
        self.assertFalse(self.lauf("nachRegelzeit()", "20:00", 0))

    def test_ueber_mitternacht(self):
        self.assertTrue(self.lauf("nachRegelzeit()", "22:00", 3 * 3600, '{"regelzeit": [360, 1440]}'))   # 01:00 nach 24:00

    def test_regelzeit_bis_mitternacht(self):
        self.assertFalse(self.lauf("nachRegelzeit()", "23:00", 3600, '{"regelzeit": [360, 1440]}'))
        self.assertTrue(self.lauf("nachRegelzeit()", "23:00", 3660, '{"regelzeit": [360, 1440]}'))

    def test_ohne_laufende_uhr_nie(self):
        self.assertFalse(self.lauf("nachRegelzeit()", "19:00", 7200, laeuft=False))
        self.assertFalse(self.lauf("gehenVergessen()", "19:00", 7200, laeuft=False))

    def test_kommen_nach_dem_ende_fragt_nicht(self):
        """Beginn nach dem Ende der Regelarbeitszeit: keine Rückfrage, die Person hat gerade erst angefangen (UX-Prüfung 05.12.2026, Punkt 4)."""
        self.assertFalse(self.lauf("nachRegelzeit()", "20:30", 600))
        self.assertFalse(self.lauf("gehenVergessen()", "20:30", 600))
        self.assertFalse(self.lauf("nachRegelzeit()", "20:00", 3600))     # Beginn genau am Ende: keine Minute in der Regelarbeitszeit

    def test_kommen_nach_eigenem_ende_fragt_nicht(self):
        """Eigene Regelzeit bis 18:00: Kommen um 18:30 fragt nicht, Kommen um 17:59 gilt um 18:01 als nach der Regelzeit."""
        self.assertFalse(self.lauf("nachRegelzeit()", "18:30", 600, '{"regelzeit": [420, 1080]}'))
        self.assertTrue(self.lauf("nachRegelzeit()", "17:59", 120, '{"regelzeit": [420, 1080]}'))

    def test_kommen_vor_beginn_fragt_nach_dem_ende(self):
        """Kommen um 05:00 vor Beginn der Regelzeit: um 20:01 nach der Regelzeit."""
        self.assertTrue(self.lauf("nachRegelzeit()", "05:00", 15 * 3600 + 60))   # 20:01

    def test_abgeschaltet_laesst_zehn_stunden_regel_stehen(self):
        self.assertTrue(self.lauf("gehenVergessen()", "08:00", 10 * 3600 + 60, '{"gehen_hinweis_regelzeit": false}'))


class RegelGehenHinweisGegen(unittest.TestCase):
    """Gespeicherte ungültige Angabe wird übersprungen, nicht abgelehnt (ältere Sicherungen bleiben lesbar)."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_gespeichert_ungueltig_wird_uebersprungen(self):
        geprueft = konfig.pruefen({konfig.GEHEN_HINWEIS_REGELZEIT: "x"}, gespeichert=True)
        self.assertNotIn(konfig.GEHEN_HINWEIS_REGELZEIT, geprueft)

    def test_zahl_ist_kein_ja_oder_nein(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.setzen({konfig.GEHEN_HINWEIS_REGELZEIT: 1})

    def test_hat_einen_sichtbaren_namen(self):
        self.assertIn(konfig.GEHEN_HINWEIS_REGELZEIT, konfig.EINSTELLUNG_NAMEN)


class UrlaubVorschauBleibenGegen(unittest.TestCase):
    """bleiben = Resturlaub nach dem Plan plus nutzbarer angesparter Urlaub; nur bei Urlaub und angespartem Urlaub."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine leere Datenbank an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.db = Db(os.path.join(ordner.name, "u.db"))

    def jahre(self, art, von, bis, heute):
        """Je Jahr der Eintrag der Vorschau."""
        return {j["jahr"]: j for j in planung.vorschau(self.db, art, date.fromisoformat(von), date.fromisoformat(bis), heute)["jahre"]}

    def test_schaltjahr_29_februar_kostet_einen_tag(self):
        """28.02.–01.03.2028 (Mo–Mi, mit dem 29.02.): 3 Tage."""
        self.db.konto_setzen(2027, 2)
        j = self.jahre("urlaub", "2028-02-28", "2028-03-01", date(2028, 1, 10))[2028]
        self.assertEqual((j["neu"], j["nach"]), (3, 27))
        self.assertEqual(j["bleiben"], 27)                                    # nur Erholungsurlaub, das Konto 2027 zählt nicht mit

    def test_ohne_angespartes_null(self):
        j = self.jahre("urlaub", "2030-03-04", "2030-03-04", date(2030, 1, 10))[2030]
        self.assertEqual(j["bleiben"], 29)

    def test_nur_wochenende_keine_jahre(self):
        """0 Tage: ein Zeitraum nur aus Samstag und Sonntag trägt nichts ein, also kein Stand."""
        v = planung.vorschau(self.db, "urlaub", date(2030, 3, 9), date(2030, 3, 10), date(2030, 1, 10))
        self.assertEqual((v["neu"], v["jahre"]), ([], []))

    def test_weniger_urlaubstage_teilzeit(self):
        konfig.setzen({"urlaub_tage": 20})
        j = self.jahre("urlaub", "2030-03-04", "2030-03-08", date(2030, 1, 10))[2030]
        self.assertEqual((j["vor"], j["bleiben"]), (20, 15))

    def test_zu_viel_urlaub_bleiben_kann_negativ_sein(self):
        """Ohne angesparten Urlaub folgt bleiben dem Resturlaub: zu viel geplant heißt bleiben unter 0."""
        j = self.jahre("urlaub", "2030-03-04", "2030-04-30", date(2030, 1, 10))[2030]
        self.assertLess(j["nach"], 0)
        self.assertEqual(j["bleiben"], j["nach"])

    def test_angespart_ohne_konto_gesperrt(self):
        v = planung.vorschau(self.db, "angespart", date(2030, 3, 4), date(2030, 3, 4), date(2030, 1, 10))
        self.assertTrue(v["gesperrt"])
        self.assertEqual((v["jahre"][0]["bleiben"], v["jahre"][0]["aus_konten"]), (-1, ""))

    def test_arten_ohne_urlaubsstand_ohne_bleiben(self):
        self.assertNotIn("bleiben", self.jahre("gleittag", "2030-03-04", "2030-03-04", date(2030, 1, 10))[2030])
        v = planung.vorschau(self.db, regeln.SONDERURLAUB, date(2030, 3, 4), date(2030, 3, 4), date(2030, 1, 10))
        self.assertTrue(all("bleiben" not in j for j in v["jahre"]))

    def test_vorschau_schreibt_nichts(self):
        planung.vorschau(self.db, "urlaub", date(2030, 3, 4), date(2030, 3, 8), date(2030, 1, 10))
        self.assertEqual(list(self.db.tage_alle()), [])


if __name__ == "__main__":
    unittest.main()
