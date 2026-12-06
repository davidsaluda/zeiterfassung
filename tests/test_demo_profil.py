# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Demo passt zum Profil (Dauerregel 18.11.2026, Funde der Code-Prüfung 19.11.2026).
Geprüft als Eigenschaften über viele Samen und viele Profile, nie als festes Muster: Jede erzeugte Demo muss
nach den geltenden Regeln eingebbar sein (Arbeitstage, Feiertage, 10-Stunden-Grenze, Urlaubsanspruch, Gleittage-Limit, Module, Homeoffice)."""
import os
import random
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import demo
from kern import feiertage
from daten import konfig
from kern import regeln
from kern import woche
from daten.db import Db

SAMEN = range(3)
HEUTE = (date(2026, 11, 18),        # wie die Design-Prüfung: Sa 03.10.2026 ist ein Feiertag im Zeitraum
         date(2031, 1, 10),         # Jahreswechsel im Zeitraum
         date(2032, 3, 5))          # Schaltjahr: 29.02.2032 im Zeitraum
PROFIL_SAMEN = 19112026
PROFIL_ZAHL = 30
WOCHENSTUNDEN = (8.0, 19.5, 20.0, 28.0, 30.0, 35.0, 38.5, 40.0, 41.0)   # Teilzeit bis Vollzeit
HO_GRENZEN = (1, 20, 50, 80, 100)
URLAUBSTAGE = (0, 1, 2, 5, 30, 40)
GLEITTAGE_MAX = (0, 1, 2, 20)
LAENDER = ("BY", "BE", "NW", "SN", "TH", "HH", "SL")
MODULE_AUS = ([], ["urlaub"], ["gleittage"], ["freizeit"], ["krank"], ["urlaub", "krank", "freizeit"], ["sonderurlaub", "kind_krank"])
ARTEN_JE_MODUL = {"urlaub": {"urlaub", "gleittag"}, "gleittage": {"gleittag"}, "freizeit": {"freizeit"},
                  "krank": {*regeln.KRANK, regeln.KRANK_IM_DIENST}, "sonderurlaub": {regeln.SONDERURLAUB}, "kind_krank": {regeln.KIND_KRANK}}
SONNTAG, SAMSTAG = 6, 5


def profile() -> list:
    """Viele Profile aus festem Zufall: jede Zahl von Arbeitstagen (1 bis 5, mehr nimmt konfig nicht an), jeder Homeoffice-Modus,
    jede Modul-Auswahl und jedes Bundesland kommen sicher vor; die übrigen Werte zufällig."""
    z = random.Random(PROFIL_SAMEN)
    modi = list(konfig.HO_MODI)
    return [{"arbeitstage": ",".join(sorted(z.sample(konfig.WERKTAGE, 1 + i % 5), key=konfig.WERKTAGE.index)),
             "wochenstunden": min(z.choice(WOCHENSTUNDEN), 24 * (1 + i % 5)), "ho_modus": modi[i % len(modi)], "ho_grenze": z.choice(HO_GRENZEN),
             "urlaub_tage": z.choice(URLAUBSTAGE), "gleittage_max": z.choice(GLEITTAGE_MAX), "bundesland": LAENDER[i % len(LAENDER)],
             "module_aus": MODULE_AUS[i % len(MODULE_AUS)]} for i in range(PROFIL_ZAHL)]


def feiertag(d: date) -> bool:
    """Gesetzlicher Feiertag oder laut Regeln freier Tag (24.12./31.12.), auch am Wochenende."""
    return d in feiertage.freie_tage(d.year)


class DemoProfilEigenschaften(unittest.TestCase):
    """Jede Demo aus jedem Profil, jedem Samen und jedem Stichtag erfüllt alle Regeln des Profils."""

    def setUp(self):
        """Legt eine Temp-Datenbank für die Demos des Tests an."""
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))     # eine Temp-Datenbank je Test, vor jeder Demo geleert (schneller als neu anlegen)

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def _demo(self, werte: dict, heute: date, samen) -> Db:
        """Regeln rückwirkend setzen und die Demo-Datenbank neu befüllen."""
        konfig.zuruecksetzen()
        konfig.aendern(werte, "rueckwirkend")
        demo.zuruecksetzen(self.db, heute, samen)
        return self.db

    def _pruefen(self, db: Db, heute: date):
        """Alle Eigenschaften einer Demo gegen die Regeln, die an `heute` gelten."""
        r = konfig.fuer(heute)
        arbeitstage = {konfig.WERKTAGE.index(x) for x in r["arbeitstage"].split(",")}
        aus = set(r["module_aus"])
        verboten = set().union(*(ARTEN_JE_MODUL[m] for m in aus if m in ARTEN_JE_MODUL))
        tage = db.tage_alle()
        self.assertTrue(tage)
        je_jahr, monate = {}, {}
        for t in tage:
            minuten = t.ho + t.dst
            self.assertLessEqual(minuten, regeln.TAG_MIN, t)
            if minuten > regeln.MAX_TAG_MIN:
                self.assertTrue(t.freigabe, f"{t.datum}: über 10 Stunden ohne Freigabe")
            if minuten or t.art:
                self.assertNotEqual(t.datum.weekday(), SONNTAG, t)
                self.assertFalse(feiertag(t.datum), f"{t.datum}: Eintrag an einem Feiertag")
            if t.art or (minuten and t.datum.weekday() != SAMSTAG):
                self.assertIn(t.datum.weekday(), arbeitstage, f"{t.datum}: kein Arbeitstag laut Profil")
            self.assertNotIn(t.art, verboten, f"{t.datum}: Art eines abgeschalteten Moduls")
            if r["ho_modus"] == "kein":
                self.assertEqual(t.ho, 0, t)
            if r["ho_modus"] == "nur":
                self.assertEqual(t.dst, 0, t)
            zahl = je_jahr.setdefault(t.datum.year, {})
            zahl[t.art] = zahl.get(t.art, 0) + 1
            m = monate.setdefault((t.datum.year, t.datum.month), [0, 0])
            m[0] += t.ho
            m[1] += minuten
        if "krank" not in aus:                                       # die Krankphase darf nicht ganz im Urlaub verschwinden
            self.assertIn("krank", {t.art for t in tage}, "kein Krank-Tag trotz Modul")
        self.assertEqual(db.jahr_einstellung(heute.year)["anspruch"], r["urlaub_tage"])
        for jahr, zahl in je_jahr.items():
            self.assertLessEqual(zahl.get("urlaub", 0), db.jahr_einstellung(jahr)["anspruch"], f"{jahr}: Urlaub über dem Anspruch")
            self.assertLessEqual(zahl.get("gleittag", 0), regeln.gleittage_max(jahr), f"{jahr}: Gleittage über dem Limit")
        if r["ho_modus"] == "grenze":
            for monat, (ho, alle) in monate.items():
                self.assertLessEqual(ho * 100, r["ho_grenze"] * alle, f"{monat}: Quote über der Grenze")
        self.assertLessEqual(round(r["wochenstunden"] * 60 / len(arbeitstage)), regeln.TAG_MIN, "Tagessoll über 24 Stunden")
        if "freizeit" not in aus:
            self.assertGreaterEqual(woche.freizeit_konto(db, heute), 0, "Freizeitkonto im Minus")

    def test_viele_profile_viele_samen(self):
        for i, werte in enumerate(profile()):
            for heute in HEUTE:
                for samen in SAMEN:
                    with self.subTest(profil=i, werte=werte, heute=heute, samen=samen):
                        self._pruefen(self._demo(werte, heute, samen), heute)

    def test_mitgelieferte_profile_und_werk(self):
        for werte in [{}] + [p["werte"] for p in konfig.PROFILE_FEST.values()]:
            for heute in HEUTE:
                for samen in range(5):
                    with self.subTest(werte=werte, heute=heute, samen=samen):
                        self._pruefen(self._demo(werte, heute, samen), heute)


class DemoFundeCodePruefung(unittest.TestCase):
    """Die Abläufe aus den Funden der Code-Prüfung vom 19.11.2026, je über viele Samen."""
    SAMEN = range(20)

    def setUp(self):
        """Legt eine Temp-Datenbank für die Demos des Tests an."""
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def _tage(self, werte: dict, samen, heute=date(2026, 11, 18)):
        """Demo mit diesen Regeln (rückwirkend) neu befüllen; Rückgabe (Datenbank, alle Tage)."""
        konfig.zuruecksetzen()
        konfig.aendern(werte, "rueckwirkend")
        demo.zuruecksetzen(self.db, heute, samen)
        return self.db, self.db.tage_alle()

    def test_vier_tage_woche_mit_40_stunden_nie_ueber_10_stunden_ohne_freigabe(self):
        for s in self.SAMEN:
            _db, tage = self._tage({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 40.0}, s)
            self.assertFalse([t.datum for t in tage if t.ho + t.dst > regeln.MAX_TAG_MIN and not t.freigabe], f"Samen {s}")

    def test_null_urlaubstage_und_ein_gleittag(self):
        for s in self.SAMEN:
            db, tage = self._tage({"urlaub_tage": 0, "gleittage_max": 1}, s)
            self.assertEqual(db.jahr_einstellung(2026)["anspruch"], 0)
            self.assertFalse([t.datum for t in tage if t.art == "urlaub"], f"Samen {s}")
            for jahr in {t.datum.year for t in tage}:
                self.assertLessEqual(sum(1 for t in tage if t.art == "gleittag" and t.datum.year == jahr), 1, f"Samen {s}, {jahr}")

    def test_keine_gleittage_bei_limit_null(self):
        for s in self.SAMEN:
            _db, tage = self._tage({"gleittage_max": 0}, s)
            self.assertFalse([t.datum for t in tage if t.art == "gleittag"], f"Samen {s}")

    def test_keine_arbeit_am_feiertag_an_einem_samstag(self):
        einheit = date(2026, 10, 3)                       # Tag der Deutschen Einheit, ein Samstag im Zeitraum der Demo
        self.assertEqual(einheit.weekday(), SAMSTAG)
        for s in self.SAMEN:
            _db, tage = self._tage({}, s)
            self.assertFalse([t for t in tage if t.datum == einheit], f"Samen {s}")

    def test_neu_bauen_wenn_sich_freie_tage_oder_limits_aendern(self):
        db, _ = self._tage({}, 1, date.today())
        for werte in ({"bundesland": "NW"}, {"gleittage_max": 1}, {"heiligabend_frei": False}, {"silvester_frei": False},
                      {"himmelfahrt_frei": True}, {"urlaub_tage": 0}, {"feiertage_eigen": [["06-01", "Betriebsfeier"]]},
                      {"feiertage_aus": ["Neujahr"]}, {"kind_krank_max": 1}, {"fasching_std": 2.0}):
            with self.subTest(werte=werte):
                konfig.zuruecksetzen()
                self.assertTrue(demo.passt(db))
                konfig.aendern(werte, "rueckwirkend")
                self.assertFalse(demo.passt(db))


if __name__ == "__main__":
    unittest.main()
