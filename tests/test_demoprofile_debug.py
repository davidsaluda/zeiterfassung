# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026 (Phase 5): Die Demo folgt jedem Profil (Erweiterung von DemoPasstZumProfil in test_neu).
Viele zufällige Profile (Teilzeit, 4-Tage-Woche, Module aus, HO-Grenze 1/50/80 %, Bundesländer, kleine Limits, Kappzeit an/aus)
mit vielen Samen und Stichtagen (Jahreswechsel, Schaltjahr, um KAPPZEIT_AB). Jeder Demo-Tag muss die Eingabeprüfung der App bestehen."""
import os
import random
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import demo, konfig, stempel
from kern import bericht, regeln, woche
from kern.feiertage import freie_tage
from tests.vorlage import frisch

PROFILE = 500                                   # zufällige Profile je Lauf (je eins mit eigenem Samen)
SAMEN_PROFILE = 2911                            # fester Zufall der Profile: ein roter Lauf lässt sich nachstellen
WOCHENSTUNDEN = (8.0, 19.5, 20.0, 24.0, 30.0, 32.0, 38.5, 40.0, 41.0)
HO_GRENZEN = (1, 50, 80)                        # 0 nimmt die Regel nicht an (1 bis 100)
TAGESGRENZEN = (480, 540, 570, 600, 615)        # Tagesgrenze in Minuten, ganze und andere Stunden (A2, 08.12.2026)
MODULE_WAHL = ("gleitzeit", "gleittage", "familientage", "freizeit", "urlaub", "krank", "sonderurlaub", "kind_krank", "monatsnachweis", "horest", "angespart")
ART_MODUL = {"urlaub": ("urlaub",), "angespart": ("urlaub", "angespart"), "familientag": ("urlaub", "familientage"), "gleittag": ("urlaub", "gleittage"), "freizeit": ("freizeit",), "krank": ("krank",),
             regeln.KRANK_IM_DIENST: ("krank",), regeln.SONDERURLAUB: ("sonderurlaub",), regeln.KIND_KRANK: ("kind_krank",)}
STICHTAGE = (date(2026, 11, 20), date(2026, 12, 10), date(2027, 1, 5), date(2027, 3, 1), date(2028, 2, 29), date(2028, 3, 10),
             date(2029, 12, 31), date(2031, 6, 18), date(2032, 1, 15), date(2032, 4, 2))


def zufallsprofil(z: random.Random) -> dict:
    """Ein gültiges, zufälliges Profil (nur Regeln, die die Demo kennen muss)."""
    tage = sorted(z.sample(range(5), z.choice((1, 2, 3, 4, 4, 5, 5))))
    werte = {"ho_modus": z.choice(tuple(konfig.HO_MODI)), "ho_grenze": z.choice(HO_GRENZEN),
             "arbeitstage": ",".join(konfig.WERKTAGE[i] for i in tage), "wochenstunden": min(z.choice(WOCHENSTUNDEN), 24 * len(tage)),   # Tagessoll höchstens 24:00 (eingaben2)
             "urlaub_tage": z.choice((0, 5, 20, 30)), "gleittage_max": z.choice((0, 1, 2, 20)),
             "module_aus": [m for m in MODULE_WAHL if z.random() < 0.25], "bundesland": z.choice(tuple(konfig.BUNDESLAENDER)),
             "heiligabend_frei": z.random() < 0.5, "silvester_frei": z.random() < 0.5,
             "regelzeit_an": z.random() < 0.7, "tagesgrenze_an": z.random() < 0.7}
    if z.random() < 0.3:
        werte.update({"kind_krank_dienst": "eigen", "kind_krank_max": z.choice((0, 1))})
    return werte


class DemoFolgtJedemProfil(unittest.TestCase):
    """Invarianten über viele zufällige Profile: Was die Demo schreibt, nähme auch die Eingabe der App an."""

    @classmethod
    def setUpClass(cls):
        """Baut alle Demos einmal (schnell genug für jeden Lauf) und merkt sie für die einzelnen Prüfungen."""
        z = random.Random(SAMEN_PROFILE)
        grenzen = random.Random(SAMEN_PROFILE + 1)          # eigener Zufall: die übrigen Profile bleiben wie vorher
        cls.laeufe = []
        try:
            for n in range(PROFILE):
                werte, heute = zufallsprofil(z), z.choice(STICHTAGE)
                werte["tagesgrenze_min"] = grenzen.choice(TAGESGRENZEN)
                konfig.zuruecksetzen()                        # jedes Profil für sich, nichts vom vorigen bleibt stehen
                konfig.aendern(werte, "rueckwirkend")
                db = frisch()
                demo.befuellen(db, heute, n)
                cls.laeufe.append(cls._auswerten(db, werte, heute, n))
        finally:
            konfig.zuruecksetzen()

    @staticmethod
    def _auswerten(db, werte: dict, heute: date, samen: int) -> dict:
        """Alles, was die Prüfungen brauchen, solange die Regeln des Profils gelten (danach setzt setUpClass sie zurück)."""
        tage = db.tage_alle()
        start = db.startwerte_lesen()
        abschnitte = db.abschnitte()
        befunde = []
        for t in tage:
            eigene = set(db.jahr_einstellung(t.datum.year)["eigene_frei"])
            arten = {x.datum: x.art for x in tage if x.datum.year == t.datum.year and x.datum < t.datum}
            minuten = t.ho + t.dst
            try:
                regeln.ganzen_tag_pruefen(t.datum, t.art, minuten, eigene, abschnitte, arten, start)
            except konfig.Meldung as e:
                befunde.append(f"{t.datum} {t.art}: {e}")
            if t.art == "freizeit" and not regeln.ist_soll_tag(t.datum, eigene, abschnitte):
                befunde.append(f"{t.datum} Freizeitausgleich an freiem Tag")
            if not regeln.tageszeit_gueltig(t.ho, t.dst, t.art):
                befunde.append(f"{t.datum} Minuten ungültig")
            if regeln.zehn_stunden_fehler(t.datum, minuten, t.freigabe):
                befunde.append(f"{t.datum} über der Tagesgrenze ohne Freigabe")
            if t.freigabe and not minuten > (regeln.tagesgrenze(t.datum) or regeln.TAG_MIN):
                befunde.append(f"{t.datum} Freigabe ohne Grund")
            if minuten and not t.art and not regeln.ist_soll_tag(t.datum, eigene, abschnitte) and t.datum.weekday() != 5:
                befunde.append(f"{t.datum} Arbeit an freiem Tag (nicht Samstag)")
            if minuten and t.datum in freie_tage(t.datum.year):
                befunde.append(f"{t.datum} Arbeit an Feiertag")             # auch am Samstag: der Kalender zeigt dort den Feiertag
            # Mit Uhrzeit (Pausen sichtbar, 05.12.2026) nur vor heute (keine Überschneidung mit der Uhr), ohne Kappzeit und mit genau den Minuten des Tages
            if t.kommen >= 0 and (t.datum >= heute or sum(stempel.kappzeit(db, t).values()) or not stempel._wie_gespeichert(t, stempel.einzeln(db, t))):
                befunde.append(f"{t.datum} mit Uhrzeit")
            if t.datum < start.ab:
                befunde.append(f"{t.datum} vor „ab“")
        if len({t.datum for t in tage}) != len(tage):
            befunde.append("ein Datum mehrfach")
        urlaub_jahr = {}
        for t in tage:
            if t.art == "urlaub":
                urlaub_jahr[t.datum.year] = urlaub_jahr.get(t.datum.year, 0) + 1
        for jahr, n in urlaub_jahr.items():
            if n + (start.urlaub if jahr == start.ab.year else 0) > db.jahr_einstellung(jahr)["anspruch"]:
                befunde.append(f"{jahr}: mehr Urlaub als Anspruch")
        aus = set(werte["module_aus"])
        for feld, module in demo.START_MODULE.items():
            if aus.intersection(module) and getattr(start, feld):
                befunde.append(f"Startwert {feld} trotz Modul aus")
        if (werte["ho_modus"] == "kein" and start.ho_min) or (werte["ho_modus"] == "nur" and start.dst_min):
            befunde.append("Startwerte passen nicht zum Homeoffice-Modus")
        if werte["ho_modus"] == "grenze" and start.ho_min * 100 > werte["ho_grenze"] * (start.ho_min + start.dst_min):
            befunde.append("Startwerte über der HO-Grenze")
        feiertage = [d for d in freie_tage(heute.year) if start.ab <= d < heute]
        return {"feiertage": feiertage, "werte": werte, "heute": heute, "samen": samen, "befunde": befunde, "tage": tage, "aus": aus,
                "arten": {t.art for t in tage}, "gleitzeit": woche.konto(db, heute),
                "freizeit": woche.freizeit_konto(db, heute), "urlaub_rest": bericht.urlaub_stand(db, heute.year)["rest"],
                "passt": demo.passt(db)}

    def _jeder(self, pruefen):
        """Ruft pruefen(lauf) je Lauf in einem eigenen subTest auf (Profil und Samen stehen in der Meldung)."""
        for lauf in self.laeufe:
            with self.subTest(samen=lauf["samen"], heute=lauf["heute"], werte=lauf["werte"]):
                pruefen(lauf)

    def test_jeder_tag_besteht_die_eingabepruefung(self):
        """Kein Urlaub, Gleittag, Sonderurlaub, Kind krank oder Freizeitausgleich an freien Tagen oder Feiertagen, Limits eingehalten,
        Minuten gültig, Freigabe nur über der Tagesgrenze, keine Arbeit an Feiertagen, nichts vor „ab“."""
        self._jeder(lambda l: self.assertEqual(l["befunde"], []))

    def test_keine_arten_abgeschalteter_module(self):
        def pruefen(l):
            """Prüft, dass die Demo keine Art eines abgeschalteten Moduls enthält."""
            verboten = {a for a, module in ART_MODUL.items() if l["aus"].intersection(module)}
            self.assertFalse(l["arten"] & verboten)
        self._jeder(pruefen)

    def test_homeoffice_nach_modus_und_grenze(self):
        def pruefen(l):
            """Prüft die Demo-Tage gegen Homeoffice-Modus und Grenze des Profils."""
            modus, tage = l["werte"]["ho_modus"], l["tage"]
            if modus == "kein":
                self.assertFalse([t.datum for t in tage if t.ho])
            if modus == "nur":
                self.assertFalse([t.datum for t in tage if t.dst])
            if modus == "grenze":
                monate = {}
                for t in tage:
                    m = monate.setdefault((t.datum.year, t.datum.month), [0, 0])
                    m[0] += t.ho
                    m[1] += t.ho + t.dst
                for (j, mo), (ho, alle) in monate.items():
                    self.assertLessEqual(ho * 100, l["werte"]["ho_grenze"] * alle, f"{mo}/{j}")
        self._jeder(pruefen)

    def test_konten_bleiben_im_plus_und_demo_passt(self):
        def pruefen(l):
            """Prüft, dass die Demo zum Profil passt und Resturlaub, Tagessoll, Freizeitkonto und Gleitzeit im erlaubten Bereich bleiben."""
            self.assertTrue(l["passt"])
            self.assertGreaterEqual(l["urlaub_rest"], 0, "Resturlaub")
            w = l["werte"]
            self.assertLessEqual(w["wochenstunden"] * 60, regeln.TAG_MIN * len(w["arbeitstage"].split(",")), "Tagessoll über 24 Stunden")
            self.assertGreaterEqual(l["freizeit"], 0, "Freizeitkonto")
            if "gleitzeit" not in l["aus"]:
                self.assertGreaterEqual(l["gleitzeit"], 0, "Gleitzeit")
        self._jeder(pruefen)

    def test_neue_funktionen_kommen_vor_wenn_erlaubt(self):
        """Freizeitkonto (Wochenendarbeit und Ausgleich) in jeder Demo mit Modul; Krank im Dienst, Sonderurlaub und Kind krank
        (je zur Hälfte gezogen) in einem Teil der Demos mit Modul."""
        mit_freizeit = [l for l in self.laeufe if "freizeit" not in l["aus"]]
        self.assertTrue(mit_freizeit)
        for l in mit_freizeit:
            with self.subTest(samen=l["samen"]):
                self.assertTrue([t for t in l["tage"] if t.datum.weekday() == 5 and t.ho + t.dst])
        self.assertTrue(any("freizeit" in l["arten"] for l in mit_freizeit))           # Freizeitausgleich als ganzer Tag
        mit_grenze = [l for l in self.laeufe if l["werte"]["ho_modus"] == "grenze" and l["werte"]["ho_grenze"] >= 50]
        for l in mit_grenze:                                                        # Daten für die Ampeln Monat und Jahr
            with self.subTest(samen=l["samen"]):
                self.assertTrue([t for t in l["tage"] if t.ho])
        self.assertTrue(any(l["feiertage"] for l in self.laeufe))                    # Feiertage im Zeitraum, frei gelassen (befunde)
        for art, modul in ((regeln.KRANK_IM_DIENST, "krank"), (regeln.SONDERURLAUB, "sonderurlaub"), (regeln.KIND_KRANK, "kind_krank")):
            erlaubt = [l for l in self.laeufe if modul not in l["aus"]]
            self.assertTrue(any(art in l["arten"] for l in erlaubt), art)

    def test_stichtage_decken_beide_seiten_von_kappzeit_ab(self):
        """Die Freigabe je Tag prüft test_jeder_tag_besteht_die_eingabepruefung; hier nur: die Stichtage liefern Tage vor und ab KAPPZEIT_AB."""
        vorher = [t for l in self.laeufe for t in l["tage"] if t.datum < regeln.KAPPZEIT_AB]
        nachher = [t for l in self.laeufe for t in l["tage"] if t.datum >= regeln.KAPPZEIT_AB]
        self.assertTrue(vorher and nachher)                  # die Stichtage decken beide Seiten ab


if __name__ == "__main__":
    unittest.main()
