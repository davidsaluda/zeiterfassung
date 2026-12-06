# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, urlaubsantrag: Erholungsurlaub und Angesparter Urlaub sind getrennte Konten. Die Vorschau nennt je Konto,
was danach bleibt; ein Antrag kann die ersten n Tage als Angesparten Urlaub buchen, den Rest als Erholungsurlaub (planung.vorschau, angespart=n)."""
import json
import os
import shutil
import tempfile
import unittest
from collections import Counter
from datetime import date

from daten import konfig, rueckgaengig
from daten.db import Db
from kern import planung
from routen import routen_zeiten
from tests.test_webapp import lesen

HEUTE = date(2027, 1, 4)
VON, BIS = date(2027, 2, 1), date(2027, 3, 12)           # Feb 2027: 20 Werktage, 01.–12.03.: 10, zusammen 30
ERHOLUNG, ANGESPART = "Erholungsurlaub", "Angesparter Urlaub"


class MitKonten(unittest.TestCase):
    """Wegwerf-Datenbank mit den Konten 2024, 2025 und 2026 je 15 Tage, Regeln ab Werk."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank mit drei Konten."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.db = Db(os.path.join(ordner.name, "u.db"))
        for j in (2024, 2025, 2026):
            self.db.konto_setzen(j, 15)

    def vorschau(self, art="urlaub", von=VON, bis=BIS, angespart=0, heute=HEUTE):
        """Vorschau des Antrags."""
        return planung.vorschau(self.db, art, von, bis, heute=heute, angespart=angespart)

    def zeilen(self, v):
        """Die Jahreszeilen der Vorschau je (Jahr, Bezeichnung)."""
        return {(j["jahr"], j["bezeichnung"]): j for j in v["jahre"]}


class BezeichnungenGetrennt(MitKonten):
    """Teil 1: sichtbare Namen der Konten und der Satz je gebuchtem Konto."""

    def test_plan_arten_heissen_wie_die_konten(self):
        self.assertEqual((planung.PLAN_ARTEN["urlaub"], planung.PLAN_ARTEN["angespart"]), (ERHOLUNG, ANGESPART))

    def test_erholungsurlaub_bleibt_ohne_angesparten(self):
        """10 Tage Erholungsurlaub (01.–12.02.): 30 → 20, es bleiben 20 Tage Erholungsurlaub, der Angesparte zählt nicht mit."""
        v = self.vorschau(bis=date(2027, 2, 12))
        self.assertEqual(list(self.zeilen(v)), [(2027, ERHOLUNG)])
        j = v["jahre"][0]
        self.assertEqual((j["vor"], j["nach"], j["bleiben"]), (30, 20, 20))
        self.assertNotIn("davon_angespart", j)

    def test_angesparter_urlaub_bleibt_nur_im_eigenen_konto(self):
        """20 Tage Angesparter Urlaub (Feb 2027): 45 → 25, es bleiben 25, ältestes Konto zuerst."""
        v = self.vorschau("angespart", bis=date(2027, 2, 26))
        self.assertEqual(list(self.zeilen(v)), [(2027, ANGESPART)])
        j = v["jahre"][0]
        self.assertEqual((j["vor"], j["nach"], j["bleiben"], j["aus_konten"]), (45, 25, 25, "15 aus 2024, 5 aus 2025"))

    def test_satz_der_oberflaeche_je_konto(self):
        """planBleibenHtml: „Danach bleiben 25 Tage Angesparter Urlaub.“, kein „davon … angespart“ mehr."""
        quelle = lesen("bausteine/planblatt.js")
        self.assertNotIn("davon_angespart", quelle)
        self.assertIn("Danach bleiben ${tage(j.bleiben)} ${esc(j.bezeichnung)}.", quelle)


class Aufteilung(MitKonten):
    """Teil 2: ein Antrag mit beiden Konten (Pflicht-Prüffall und Grenzfälle)."""

    def test_pflichtfall_30_tage_davon_20_angespart(self):
        v = self.vorschau(angespart=20)
        self.assertEqual(len(v["neu"]), 30)
        z = self.zeilen(v)
        self.assertEqual(list(z), [(2027, ANGESPART), (2027, ERHOLUNG)])
        a, e = z[(2027, ANGESPART)], z[(2027, ERHOLUNG)]
        self.assertEqual((a["neu"], a["vor"], a["nach"], a["bleiben"], a["aus_konten"]), (20, 45, 25, 25, "15 aus 2024, 5 aus 2025"))
        self.assertEqual((e["neu"], e["vor"], e["nach"], e["bleiben"]), (10, 30, 20, 20))
        self.assertFalse(v["gesperrt"])

    def test_eintragen_schreibt_beide_arten_und_rueckgaengig_nimmt_beide(self):
        """Die Konten der geschriebenen Tage folgen der Vorschau; ein Rückgängig nimmt alle 30 Tage zurück."""
        v = self.vorschau(angespart=20)
        r = routen_zeiten.planen(self.db, "urlaub", v, angespart=20)
        self.assertEqual(r["eingetragen"], 30)
        tage = [t for t in self.db.tage_alle() if VON <= t.datum <= BIS]
        self.assertEqual(Counter(t.art for t in tage), {"angespart": 20, "urlaub": 10})
        self.assertEqual(Counter(t.konto for t in tage if t.art == "angespart"), {2024: 15, 2025: 5})
        self.assertEqual(max(t.datum for t in tage if t.art == "angespart"), date(2027, 2, 26))   # die ersten 20 Tage
        self.assertIn(ANGESPART, r["rueckgaengig"]["text"])
        self.assertIn(ERHOLUNG, r["rueckgaengig"]["text"])
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual([t for t in self.db.tage_alle() if t.art], [])

    def test_geplant_zeigt_beide_arten(self):
        routen_zeiten.planen(self.db, "urlaub", self.vorschau(angespart=20), angespart=20)
        z = planung.zeitraeume(self.db, heute=HEUTE)
        self.assertEqual([(x["titel"], x["von"], x["bis"], x["tage"]) for x in z],
                         [(ANGESPART, "2027-02-01", "2027-02-26", 20), (ERHOLUNG, "2027-03-01", "2027-03-12", 10)])

    def test_null_wie_heute(self):
        self.assertEqual(self.vorschau(angespart=0), self.vorschau())

    def test_alle_tage_angespart_ohne_erholungszeile(self):
        """n = alle Tage des Zeitraums (Feb 2027: 20 Werktage): nur das Konto Angesparter Urlaub."""
        v = self.vorschau(bis=date(2027, 2, 28), angespart=20)
        self.assertEqual(list(self.zeilen(v)), [(2027, ANGESPART)])

    def test_mehr_als_frei_gesperrt(self):
        """46 Tage Angesparter Urlaub bei 45 freien: gesperrt mit Warnung wie bei Art Angesparter Urlaub."""
        v = self.vorschau(bis=date(2027, 4, 9), angespart=46)
        self.assertTrue(v["gesperrt"])
        self.assertTrue(self.zeilen(v)[(2027, ANGESPART)]["warnung"])

    def test_konto_2023_in_2027_nicht_nutzbar(self):
        """Nur ein Konto aus 2023 (3 Jahre: bis 2026 nutzbar): 1 Tag Angesparter Urlaub in 2027 ist gesperrt."""
        for j in (2024, 2025, 2026):
            self.db.konto_setzen(j, 0)
        self.db.konto_setzen(2023, 15)
        self.assertTrue(self.vorschau(angespart=1)["gesperrt"])

    def test_zu_viel_erholungsurlaub_warnt_ohne_sperre(self):
        """45 Tage Erholungsurlaub bei 30: Warnung, aber nicht gesperrt (wie heute)."""
        v = self.vorschau(bis=date(2027, 4, 30), angespart=1)
        e = self.zeilen(v)[(2027, ERHOLUNG)]
        self.assertLess(e["nach"], 0)
        self.assertTrue(e["warnung"])
        self.assertFalse(e["gesperrt"])

    def test_feiertage_zaehlen_nicht(self):
        """22.03.–02.04.2027 mit Karfreitag 26.03. und Ostermontag 29.03.: 8 Tage, die ersten 4 angespart (22.–25.03.)."""
        v = self.vorschau(von=date(2027, 3, 22), bis=date(2027, 4, 2), angespart=4)
        self.assertEqual(len(v["neu"]), 8)
        z = self.zeilen(v)
        self.assertEqual((z[(2027, ANGESPART)]["neu"], z[(2027, ERHOLUNG)]["neu"]), (4, 4))

    def test_jahreswechsel_je_jahr_eigener_stand(self):
        """20.12.2027–07.01.2028: 2027 acht Tage (24. und 31.12. frei), 2028 vier (06.01. Feiertag); 10 angespart = 8 in 2027 und 2 in 2028.
        Die Herkunft je Jahr folgt den geschriebenen Tagen."""
        v = self.vorschau(von=date(2027, 12, 20), bis=date(2028, 1, 7), angespart=10, heute=date(2027, 12, 1))
        z = self.zeilen(v)
        self.assertEqual(list(z), [(2027, ANGESPART), (2028, ANGESPART), (2028, ERHOLUNG)])
        self.assertEqual([z[k]["neu"] for k in z], [8, 2, 2])
        routen_zeiten.planen(self.db, "urlaub", v, angespart=10)
        for jahr in (2027, 2028):
            konten = Counter(t.konto for t in self.db.tage_alle() if t.art == "angespart" and t.datum.year == jahr)
            self.assertEqual(z[(jahr, ANGESPART)]["aus_konten"], ", ".join(f"{n} aus {k}" for k, n in sorted(konten.items())))

    def test_schaltjahr(self):
        """28.02.–03.03.2028 (Mo–Fr, mit dem 29.02.): 5 Tage, 3 angespart (bis 01.03.), 2 Erholungsurlaub."""
        v = self.vorschau(von=date(2028, 2, 28), bis=date(2028, 3, 3), angespart=3, heute=date(2028, 1, 10))
        z = self.zeilen(v)
        self.assertEqual((z[(2028, ANGESPART)]["neu"], z[(2028, ERHOLUNG)]["neu"]), (3, 2))

    def test_teilzeit_weniger_erholungsurlaub(self):
        konfig.setzen({"urlaub_tage": 20})
        e = self.zeilen(self.vorschau(bis=date(2027, 2, 12), angespart=5))[(2027, ERHOLUNG)]
        self.assertEqual((e["vor"], e["nach"]), (20, 15))

    def test_ungueltige_zahl(self):
        """n unter 0, über den Tagen des Zeitraums oder bei einer anderen Art: PlanFehler mit lesbarer Meldung."""
        for art, n in (("urlaub", -1), ("urlaub", 31), ("gleittag", 1), ("angespart", 1)):
            with self.subTest(art=art, n=n), self.assertRaises(planung.PlanFehler):
                self.vorschau(art, angespart=n)


class Oberflaeche(unittest.TestCase):
    """Feld „Davon Angesparter Urlaub“ im Blatt und Hilfe."""

    def test_feld_und_anfrage(self):
        quelle = lesen("bausteine/planblatt.js")
        self.assertIn('stepper("pl-angespart"', quelle)
        self.assertIn("Davon Angesparter Urlaub", quelle)
        self.assertEqual(quelle.count("angespart: planAngespart"), 1)        # eine Anfrage (planAnfrage) für Vorschau und Eintragen
        self.assertIn("planAnfrage(true)", quelle)
        self.assertIn("planAnfrage(false)", quelle)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_feld_nur_mit_modul_und_freiem_konto(self):
        """Das Feld erscheint nur bei Erholungsurlaub, Modul „angespart“ an und einem nutzbaren Konto mit freien Tagen (naechstes_konto)."""
        from tests.test_ui_abwesenheit import node
        for modul_an, konto, art, sichtbar in ((True, 2025, "urlaub", True), (True, None, "urlaub", False), (False, 2025, "urlaub", False),
                                               (True, 2025, "gleittag", False)):
            with self.subTest(modul_an=modul_an, konto=konto, art=art):
                vorher = f"window.urlaubDaten = {{naechstes_konto: {json.dumps(konto)}}}; planArt = {json.dumps(art)};"
                konfig_ = {"module_aus": [] if modul_an else ["angespart"]}
                self.assertEqual("pl-angespart" in node("seiten/urlaub.js", "planAufteilungHtml()", konfig=konfig_, vorher=vorher), sichtbar)

    def test_hilfe_nennt_aufteilung(self):
        self.assertIn("Davon Angesparter Urlaub", lesen("seiten/hilfe.js"))


if __name__ == "__main__":
    unittest.main()
