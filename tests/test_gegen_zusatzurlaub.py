# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zu „Zusatzurlaub“ (Auftrag des Entwicklers vom 23.11.2026), nur aus der Spezifikation geschrieben, ohne den Code
des bauenden Zweigs. Geprüft wird über bericht.urlaub_stand (= GET /api/urlaub/<J>: Felder anspruch, rest, uebertrag, konten) und
konfig.aendern (Regel unter Einstellungen → Arbeitszeit und Regeln, zeitabhängig). Bis die Funktion gebaut ist, dürfen diese Tests rot sein.

Spezifikation kurz: Regel „Zusatzurlaub“ mit Art „keiner“ (ab Werk), „Schwerbehinderung“ (§ 208 SGB IX: 5 Tage bei 5-Tage-Woche,
anteilig nach Arbeitstagen je Woche; beginnt oder endet sie im Jahr: 1/12 je vollem Monat, Bruchteile ab 0,5 auf einen ganzen Tag
aufrunden; gilt für Beamte Bayern genauso) oder „eigener Wert“ (0–30 Tage je Jahr). Zusatzurlaub erhöht den Jahresanspruch und wird vor
dem Erholungsurlaub verbraucht. Übertrag und Frist wie beim Erholungsurlaub (Angestellte 31.03., Beamte Bayern 30.06.); beim automatischen
Ansparen am 30.06. zählt nur der Rest aus Erholungsurlaub, ein Rest an Zusatzurlaub verfällt; die Höchstgrenze fürs Ansparen ist die
Hälfte des Erholungsurlaubs OHNE Zusatzurlaub (absolut 15).

Alle Erwartungswerte sind von Hand gerechnet, Rechenweg im Docstring. Anspruch ab Werk 30, Bayern, Mo–Fr; Urlaubstage in Wochen ohne
Feiertag (Juli/Anfang August 2025). Hilfen (heute_ist, werktage, urlaub, stand, konto) kommen aus den Gegentests zum Resturlaub.

Rundung (§ 208 Abs. 2 SGB IX): Entscheidung des Entwicklers 23.11.2026: immer aufrunden, jeder Bruchteil zugunsten der Person auf einen ganzen
Tag (4,17 → 5; 0,42 → 1; 2,25 → 3). Vorher nahmen diese Tests an, dass ein Bruchteil < 0,5 entfällt.
ANNAHME volle Monate: Beginn am 1. eines Monats zählt diesen Monat voll, Beginn am 15.03. erst ab April; Ende am 30.06. zählt Juni voll.
Beginn und Ende werden als zeitabhängige Regel gesetzt (konfig.aendern „ab_datum“), Ende = ab dem Folgetag Art „keiner“."""
import unittest
from datetime import date

from daten import konfig
from daten.db import Abschnitt
try:   # Hilfen aus fix/ansparen; bis zum Zusammenführen fehlen sie in diesem Zweig
    from tests.test_gegen_resturlaub import BEAMTE_BY, DIENST_SCHLUESSEL, Basis, konto, stand, urlaub, werktage
except ImportError:
    raise unittest.SkipTest("braucht tests/test_gegen_resturlaub.py aus fix/ansparen (nach dem Zusammenführen)")
from tests.vorlage import frisch

# ---------------------------------------------------------------- ANNAHMEN über Namen (an den Bau anpassen)
ZUSATZ_ART_SCHLUESSEL = "zusatzurlaub_art"           # Regel in daten/konfig.py (STANDARD, GRENZEN/Prüfung)
ZUSATZ_TAGE_SCHLUESSEL = "zusatzurlaub_tage"         # Tage je Jahr bei Art „eigen“, 0–30
KEINER, SCHWER, EIGEN = "keiner", "schwerbehinderung", "eigen"
ZUSATZ_FELD = "zusatzurlaub"                         # Feld in bericht.urlaub_stand für „davon Zusatzurlaub: N“
# --------------------------------------------------------------------------------------------------------------------


def zusatz(art: str, tage: int = None, modus: str = "rueckwirkend", ab: str = None) -> None:
    """Setzt die Regel Zusatzurlaub (Art, bei „eigen“ die Tage) ab dem Datum ab oder rückwirkend."""
    werte = {ZUSATZ_ART_SCHLUESSEL: art}
    if tage is not None:
        werte[ZUSATZ_TAGE_SCHLUESSEL] = tage
    konfig.aendern(werte, modus, ab)


def anspruch(jahr: int, heute: date = date(2026, 12, 1)) -> int:
    """Jahresanspruch laut urlaub_stand (inkl. Zusatzurlaub) mit leerer Datenbank."""
    return stand(frisch(), jahr, heute)["anspruch"]


def mit_2025():
    """Leere Datenbank mit einem Bürotag Do 02.01.2025 (kein Urlaub): Der Übertrag zählt erst ab dem ersten Jahr mit Einträgen,
    ohne einen Eintrag 2025 gäbe es keinen Rest 2025 (Nachtrag beim Zusammenführen 23.11.2026, Erwartungen unverändert)."""
    db = frisch()
    db.tag_setzen(date(2025, 1, 2), 0, 480, "", "")
    return db


class Hoehe(Basis):
    """Höhe des Zusatzurlaubs je Art, Arbeitswoche und Zeitraum im Jahr 2026."""

    def test_keiner_wie_heute(self):
        """Art „keiner“ (ab Werk): Anspruch 30, Rest 30, Zusatzurlaub 0 (Feld fehlt oder 0)."""
        zusatz(KEINER)
        st = stand(frisch(), 2026, date(2026, 12, 1))
        self.assertEqual((st["anspruch"], st["rest"]), (30, 30))
        self.assertFalse(st.get(ZUSATZ_FELD))

    def test_ab_werk_keiner(self):
        """Ohne Einstellung gilt „keiner“: Anspruch 30."""
        self.assertEqual(konfig.CFG.get(ZUSATZ_ART_SCHLUESSEL), KEINER)
        self.assertEqual(anspruch(2026), 30)

    def test_fuenf_tage_woche(self):
        """Schwerbehinderung, Mo–Fr: 5 · 5/5 = 5 → Anspruch 30 + 5 = 35, „davon Zusatzurlaub: 5“."""
        zusatz(SCHWER)
        st = stand(frisch(), 2026, date(2026, 12, 1))
        self.assertEqual((st["anspruch"], st[ZUSATZ_FELD]), (35, 5))

    def test_drei_tage_woche(self):
        """Mo–Mi, Anspruch 18: 5 · 3/5 = 3 → 18 + 3 = 21."""
        konfig.aendern({"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24, "urlaub_tage": 18}, "rueckwirkend")
        zusatz(SCHWER)
        self.assertEqual(anspruch(2026), 21)

    def test_vier_tage_woche(self):
        """Mo–Do, Anspruch 24: 5 · 4/5 = 4 → 24 + 4 = 28."""
        konfig.aendern({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 32, "urlaub_tage": 24}, "rueckwirkend")
        zusatz(SCHWER)
        self.assertEqual(anspruch(2026), 28)

    def test_beginn_15_03(self):
        """Beginn 15.03.2026: volle Monate April–Dezember = 9 → 9/12 · 5 = 3,75 → aufrunden 4 → 2026: 34; 2027 ganzes Jahr: 35.
        Entscheidung des Entwicklers 23.11.2026: immer aufrunden (Wert unverändert)."""
        zusatz(SCHWER, modus="ab_datum", ab="2026-03-15")
        self.assertEqual(anspruch(2026), 34)
        self.assertEqual(anspruch(2027, date(2027, 12, 1)), 35)

    def test_beginn_01_03(self):
        """Beginn 01.03.2026: März–Dezember = 10 → 10/12 · 5 = 4,17 → aufgerundet 5 → 35."""
        zusatz(SCHWER, modus="ab_datum", ab="2026-03-01")
        self.assertEqual(anspruch(2026), 35)   # Entscheidung des Entwicklers 23.11.2026: immer aufrunden (vorher Annahme: abrunden → 34)

    def test_beginn_01_12(self):
        """Beginn 01.12.2026: nur Dezember → 1/12 · 5 = 0,42 → aufgerundet 1 → 31."""
        zusatz(SCHWER, modus="ab_datum", ab="2026-12-01")
        self.assertEqual(anspruch(2026), 31)   # Entscheidung des Entwicklers 23.11.2026: immer aufrunden

    def test_drei_tage_woche_beginn_15_03(self):
        """Mo–Mi, Anspruch 18, Beginn 15.03.2026: April–Dezember = 9 → 9/12 · 3 = 2,25 → aufgerundet 3 → 21."""
        konfig.aendern({"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24, "urlaub_tage": 18}, "rueckwirkend")
        zusatz(SCHWER, modus="ab_datum", ab="2026-03-15")
        self.assertEqual(anspruch(2026), 21)   # Entscheidung des Entwicklers 23.11.2026: immer aufrunden

    def test_sechs_tage_woche(self):
        """Mo–Sa das ganze Jahr 2026 (Abschnitt, die Regel kennt nur Mo–Fr): 5 · 6/5 = 6 → 30 + 6 = 36, „davon Zusatzurlaub: 6“."""
        zusatz(SCHWER)
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 48.0, "teilzeit", "Mo,Di,Mi,Do,Fr,Sa"))
        st = stand(db, 2026, date(2026, 12, 1))
        self.assertEqual((st["anspruch"], st[ZUSATZ_FELD]), (36, 6))

    def test_ende_30_06(self):
        """Ende 30.06.2026 (ab 01.07. „keiner“): Januar–Juni = 6 → 6/12 · 5 = 2,5 → aufrunden 3 → 33; 2027: 30.
        Entscheidung des Entwicklers 23.11.2026: immer aufrunden (Wert unverändert)."""
        zusatz(SCHWER)
        zusatz(KEINER, modus="ab_datum", ab="2026-07-01")
        self.assertEqual(anspruch(2026), 33)
        self.assertEqual(anspruch(2027, date(2027, 12, 1)), 30)

    def test_eigener_wert(self):
        """Eigener Wert 3: 30 + 3 = 33, „davon Zusatzurlaub: 3“."""
        zusatz(EIGEN, 3)
        st = stand(frisch(), 2026, date(2026, 12, 1))
        self.assertEqual((st["anspruch"], st[ZUSATZ_FELD]), (33, 3))

    def test_eigener_wert_grenzen(self):
        """0 und 30 sind erlaubt, 31 und −1 nicht (Eingabe prüfen)."""
        for gut in (0, 30):
            with self.subTest(tage=gut):
                zusatz(EIGEN, gut)
                self.assertEqual(anspruch(2026), 30 + gut)
        for schlecht in (31, -1):
            with self.subTest(tage=schlecht), self.assertRaises(konfig.KonfigFehler):
                zusatz(EIGEN, schlecht)

    def test_beamte_genauso(self):
        """Beamte Bayern, Schwerbehinderung, Mo–Fr: ebenfalls 30 + 5 = 35."""
        konfig.aendern({DIENST_SCHLUESSEL: BEAMTE_BY}, "rueckwirkend")
        zusatz(SCHWER)
        self.assertEqual(anspruch(2026), 35)


class Verlauf(Basis):
    """Monatsverlauf (Tabelle „Verlauf“ der Urlaub-Seite) enthält den Zusatzurlaub, auch im Folgejahr (Gate 24.11.2026: Bild zeigte 54 statt 59)."""

    def test_verlauf_mit_zusatz_ueber_jahreswechsel(self):
        """Eigener Wert 5 ab 01.01.2027, heute 15.11.2026 (Folgejahr wird geplant). 2026: Urlaub Mo 14.12.–Do 17.12. (4 Tage, ohne 24. und 31.12.),
        Verlauf Jan 30, Dez 30 − 4 = 26. 2027: Anspruch 30 + 5 = 35, Übertrag 26 → Jan bis Dez 61 (nichts genommen)."""
        zusatz(EIGEN, 5, modus="ab_datum", ab="2027-01-01")
        db = frisch()
        urlaub(db, werktage(date(2026, 12, 14), 4))
        alt, neu = stand(db, 2026, date(2026, 11, 15)), stand(db, 2027, date(2026, 11, 15))
        self.assertEqual((alt["verlauf"][0]["rest_nach"], alt["verlauf"][-1]["rest_nach"]), (30, 26))
        self.assertEqual((neu["anspruch"], neu["uebertrag"]), (35, 26))
        self.assertEqual({v["rest_nach"] for v in neu["verlauf"]}, {61})


class AngestellteRest(Basis):
    """Angestellte mit Schwerbehinderung 2025 und 2026 (Anspruch je 35): der Rest inkl. Zusatzurlaub gilt bis 31.03., danach verfällt er."""

    def test_rest_mit_zusatz_bis_31_03(self):
        """2025: 3 Tage genommen (Di 01.07.–Do 03.07.) → Rest 35 − 3 = 32 (Zusatz zuerst: Zusatz 2, Erholung 30).
        31.03.2026: 35 + 32 = 67; 01.04.2026: die 32 verfallen voraussichtlich → 35. Übertrag 2026 = 32."""
        zusatz(SCHWER)
        db = frisch()
        urlaub(db, werktage(date(2025, 7, 1), 3))
        st = stand(db, 2026, date(2026, 3, 31))
        self.assertEqual((st["rest"], st["uebertrag"]), (67, 32))
        self.assertEqual(stand(db, 2026, date(2026, 4, 1))["rest"], 35)


class BeamteAnsparen(Basis):
    """Beamte Bayern mit Modul „angesparter Urlaub“ und Schwerbehinderung 2025 und 2026 (Anspruch je 30 + 5 = 35)."""

    def db(self, genommen_2025: int):
        """Beamte, Zusatzurlaub Schwerbehinderung, 2025 genommen_2025 Urlaubstage ab Di 01.07.2025 (Juli/Anfang August ohne Feiertag)."""
        konfig.aendern({DIENST_SCHLUESSEL: BEAMTE_BY}, "rueckwirkend")
        zusatz(SCHWER)
        db = frisch()
        urlaub(db, werktage(date(2025, 7, 1), genommen_2025))
        return db

    def test_zusatz_wird_zuerst_verbraucht(self):
        """2025: 27 genommen (bis Mi 06.08.) → Rest 35 − 27 = 8. Zusatz zuerst: Zusatz 5 − 5 = 0, Erholung 30 − 22 = 8
        → 01.07.2026 Konto 2025 = 8 (≤ 15), nichts verfällt. Bei Erholung zuerst wären es Erholung 3 → Konto 3, Zusatz 5 verfiele.
        Rest 2026 = 35 + 8 − 8 = 35."""
        st = stand(self.db(27), 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 8)
        self.assertEqual(st["rest"], 35)

    def test_hoechstgrenze_ohne_zusatz(self):
        """2025: 3 genommen → Rest 32 (Zusatz 2, Erholung 30). 30.06.2026: 35 + 32 = 67.
        01.07.2026: Max = 30 / 2 = 15 (nicht 35 / 2 = 17,5; beide über der absoluten 15, darum trennt erst der Fall darunter); nur Erholung 30 zählt → Konto 2025 = 15, verfallen 15 Erholung + 2 Zusatz.
        Rest 2026 = 35 + 32 − 15 − 17 = 35."""
        db = self.db(3)
        self.assertEqual(stand(db, 2026, date(2026, 6, 30))["rest"], 67)
        st = stand(db, 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 15)
        self.assertEqual(st["rest"], 35)

    def test_hoechstgrenze_unter_15_ohne_zusatz(self):
        """Erholungsurlaub 20, Schwerbehinderung Mo–Fr → Anspruch 25 (2025 und 2026); 2025 nichts genommen → Rest 25 (Zusatz 5, Erholung 20).
        01.07.2026: Max = 20 / 2 = 10 (falsch wären 25 / 2 = 12,5 oder Ansparen inkl. Zusatz) → Konto 2025 = 10,
        verfallen 10 Erholung + 5 Zusatz = 15. Rest 2026 = 25 + 25 − 10 − 15 = 25."""
        konfig.aendern({DIENST_SCHLUESSEL: BEAMTE_BY, "urlaub_tage": 20}, "rueckwirkend")
        zusatz(SCHWER)
        st = stand(mit_2025(), 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 10)
        self.assertEqual(st["rest"], 25)

    def test_hoechstgrenze_drei_tage_woche(self):
        """Mo–Mi, Erholung 18 + Zusatz 5 · 3/5 = 3 → 21; 2025 nichts genommen → Rest 21.
        01.07.2026: Max = 18 / 2 = 9 (nicht 21 / 2 = 10,5) → Konto 2025 = 9, verfallen 9 + 3 = 12; Rest 2026 = 21 + 21 − 9 − 12 = 21."""
        konfig.aendern({DIENST_SCHLUESSEL: BEAMTE_BY, "arbeitstage": "Mo,Di,Mi", "wochenstunden": 24, "urlaub_tage": 18}, "rueckwirkend")
        zusatz(SCHWER)
        st = stand(mit_2025(), 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 9)
        self.assertEqual(st["rest"], 21)

if __name__ == "__main__":
    unittest.main()
