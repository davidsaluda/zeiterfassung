# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zu „Eigene Frist“ beim Dienstverhältnis (Entscheidung des Entwicklers 23.11.2026 11:30, für Beamte von Bund und anderen
Ländern), nur aus der Spezifikation geschrieben, ohne den Code des bauenden Zweigs. Geprüft wird über bericht.urlaub_stand (= GET /api/urlaub/<J>),
zutun.eintraege (Karte „Zu tun“), routen_zeiten.tag_speichern (Art „angespart“) und konfig (Regeln). Bis die Funktion gebaut ist, dürfen sie rot sein.

Spezifikation kurz: Regel dienstverhaeltnis bekommt die Wahl „Eigene Frist“. Nur dort wirken zwei Regeln: resturlaub_frist (Tag und Monat
im Folgejahr, TT.MM., 01.01. bis 31.12. ohne 29.02., ab Werk 31.03.) und resturlaub_ansparen (ab Werk nein: Rest verfällt an der Frist sicher;
ja: wie Beamte Bayern als Konto angespart, höchstens die Hälfte des Erholungsurlaubs ohne Zusatz, absolut 15, nur mit Modul „angespart“).
Kein „voraussichtlich“, kein „Resturlaub behalten“; Hinweis in „Zu tun“ 42/14 Tage vor der Frist wie bisher. Kappung der Gleitzeit ab Werk aus.
Ab Werk bleibt „Angestellte und andere“. Es gilt der Wert am 01.01. des Urlaubsjahres. Sync blieb dafür Format 7 (seit 25.11.2026 Format 8 wegen der Einträge je Tag).

Alle Erwartungswerte von Hand gerechnet (Anspruch 30, Bayern, Mo–Fr; Urlaub 2025 ab Di 01.07.2025, März 2026 ohne Feiertag).
Rest = Anspruch + Übertrag − genommen; vor der Frist verbraucht Urlaub zuerst den Vorjahresrest. Hilfen aus den Gegentests zum Resturlaub."""
import pathlib
import unittest
from datetime import date

from daten import konfig
from daten import sync
from kern import zutun
from routen import routen_urlaub
from routen import routen_zeiten
from routen.eingabe import Fehler
from tests.test_gegen_resturlaub import (ANDERE_KENNUNGEN, BEAMTE_BY, DIENST_SCHLUESSEL, MAERZ_2026_4, Basis, heute_ist, konto, rest_2025,
                                        stand, urlaub)
from tests.vorlage import frisch

# ---------------------------------------------------------------- an den Bau anpassen (Namen, die die Spezifikation nur andeutet)
DIENST_EIGEN = "eigen"                         # neuer Wert der Regel dienstverhaeltnis („Eigene Frist“)
FRIST_SCHLUESSEL = "resturlaub_frist"          # Regel: Frist als Text „MM-TT“ (Eingabe TT.MM. auf der Seite)
ANSPAREN_SCHLUESSEL = "resturlaub_ansparen"    # Regel: Schalter ja/nein (bool)
BEHALTEN_SCHLUESSEL = "resturlaub_behalten"    # wie in den Gegentests zum Resturlaub (PUT /api/urlaub)
FRIST_AB_WERK = "03-31"
DESIGN_ZUSTAND = "einstellungen/regeln-dienstverhaeltnis-eigen"
WURZEL = pathlib.Path(__file__).resolve().parent.parent
# --------------------------------------------------------------------------------------------------------------------


def frist_wert(tag: int, monat: int) -> str:
    """Frist im gespeicherten Format „MM-TT“."""
    return f"{monat:02d}-{tag:02d}"


def hinweise(db, heute: date, frist_text: str) -> list:
    """Einträge der Karte „Zu tun“ am Tag heute, die die Frist nennen und keine der vorhandenen Kennungen tragen: [(Stufe, Text)]."""
    with heute_ist(heute) as h:
        r = zutun.eintraege(db, h, {})
    return [(e["stufe"], e["text"]) for e in r if e["id"] not in ANDERE_KENNUNGEN and frist_text in e["text"]]


class EigenBasis(Basis):
    """Basis mit „Eigene Frist“ (rückwirkend) und Datenbank Rest 2025 = 10, 4 Tage Urlaub im März 2026."""

    def eigen(self, frist: str = None, ansparen: bool = None, modul_angespart: bool = True) -> None:
        """Dienstverhältnis „Eigene Frist“, wahlweise mit Frist, Ansparen und abgeschaltetem Modul „angesparter Urlaub“."""
        werte = {DIENST_SCHLUESSEL: DIENST_EIGEN}
        if frist is not None:
            werte[FRIST_SCHLUESSEL] = frist
        if ansparen is not None:
            werte[ANSPAREN_SCHLUESSEL] = ansparen
        konfig.aendern(werte, "rueckwirkend")
        if not modul_angespart:
            konfig.aendern({"module_aus": ["angespart"]}, "rueckwirkend")

    def db(self, rest: int = 10, tage_2026=MAERZ_2026_4):
        """Rest 2025 = rest, dazu Urlaub 2026 an den Tagen tage_2026 (vor jeder Frist ab 06.03.)."""
        db = frisch()
        rest_2025(db, rest)
        urlaub(db, tage_2026)
        return db


class AbWerk(EigenBasis):
    """Regeln ab Werk: Dienstverhältnis bleibt „angestellt“, Frist 31.03., Ansparen nein; Sync-Format bleibt 7."""

    def test_wahl_vorhanden(self):
        """„Eigene Frist“ ist eine Wahl beim Dienstverhältnis; ab Werk gilt weiter „angestellt“."""
        self.assertIn(DIENST_EIGEN, konfig.DIENSTVERHAELTNISSE)
        self.assertEqual(konfig.STANDARD[DIENST_SCHLUESSEL], "angestellt")

    def test_neue_regeln_ab_werk(self):
        """resturlaub_frist 31.03., resturlaub_ansparen nein; auch in fuer() (alte Regelstände ohne die Schlüssel bekommen die Vorgabe)."""
        self.assertEqual(konfig.STANDARD[FRIST_SCHLUESSEL], FRIST_AB_WERK)
        self.assertIs(konfig.STANDARD[ANSPAREN_SCHLUESSEL], False)
        w = konfig.fuer(date(2026, 1, 1))
        self.assertEqual(w[FRIST_SCHLUESSEL], FRIST_AB_WERK)
        self.assertIs(w[ANSPAREN_SCHLUESSEL], False)

    def test_sync_format_mit_eigener_frist(self):
        """Die Regeln der eigenen Frist kamen im damals unveröffentlichten Format 7 dazu; seit 25.11.2026 Format 8 (Einträge je Tag), seit 29.11.2026 Format 9 (Kürzung bei Elternzeit),
        seit 01.12.2026 Format 10 (ignorierte Befunde von „Daten prüfen“), seit 02.12.2026 Format 11 (Pause von Hand 0 je Eintrag), seit 09.12.2026 Format 12 (Dienstbefreiung)."""
        self.assertEqual(sync.FORMAT, 12)

    def test_eigen_ohne_angaben_frist_31_03_verfall_sicher(self):
        """„Eigene Frist“ ohne weitere Angabe: Frist 31.03.2026, Ansparen nein. 31.03.: 30 + 10 − 4 = 36; 01.04.: 6 verfallen sicher → 30."""
        self.eigen()
        db = self.db()
        self.assertEqual(stand(db, 2026, date(2026, 3, 31))["rest"], 36)
        st = stand(db, 2026, date(2026, 4, 1))
        self.assertEqual(st["frist"], "2026-03-31")
        self.assertEqual(st["rest"], 30)
        self.assertTrue(st["frist_sicher"])
        self.assertFalse(st["frist_ansparen"])
        self.assertIsNone(konto(st, 2025))


class Pruefung(EigenBasis):
    """Eingaben der Frist: TT.MM., 01.01. bis 31.12., kein 29.02.; Ansparen nur ja/nein."""

    def test_gueltige_fristen(self):
        """01.01., 28.02., 30.06., 30.09., 31.12. werden angenommen und so gespeichert."""
        for t, m in ((1, 1), (28, 2), (30, 6), (30, 9), (31, 12)):
            with self.subTest(frist=frist_wert(t, m)):
                self.eigen(frist_wert(t, m))
                self.assertEqual(konfig.fuer(date(2027, 1, 1))[FRIST_SCHLUESSEL], frist_wert(t, m))

    def test_ungueltige_fristen(self):
        """29.02. (nicht jedes Jahr da), 30.02., 31.04., 31.06., 00.01., 32.12., 01.13., Leertext, ohne Punkt, ISO, Zahl: KonfigFehler."""
        for v in ("02-29", "02-30", "04-31", "06-31", "01-00", "12-32", "13-01", "", "0331", "2026-03-31", "31.03.", "x", 331, None):
            with self.subTest(frist=v):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.aendern({FRIST_SCHLUESSEL: v}, "rueckwirkend")

    def test_ansparen_nur_ja_nein(self):
        """Ansparen ist ein Schalter: Text oder Zahl → KonfigFehler; True/False gehen."""
        for v in ("ja", 1, None):
            with self.subTest(ansparen=v):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.aendern({ANSPAREN_SCHLUESSEL: v}, "rueckwirkend")
        konfig.aendern({ANSPAREN_SCHLUESSEL: True}, "rueckwirkend")
        self.assertIs(konfig.fuer(date(2026, 1, 1))[ANSPAREN_SCHLUESSEL], True)


class Frist3112(EigenBasis):
    """Frist 31.12.: der Rest 2025 gilt das ganze Jahr 2026 und verfällt am Jahreswechsel sicher."""

    def test_rest_gilt_ganzes_jahr(self):
        """31.12.2026: 30 + 10 − 4 = 36 (nichts verfallen), Frist 2026-12-31."""
        self.eigen(frist_wert(31, 12))
        st = stand(self.db(), 2026, date(2026, 12, 31))
        self.assertEqual(st["frist"], "2026-12-31")
        self.assertEqual(st["rest"], 36)
        self.assertFalse(st["frist_vorbei"])

    def test_jahreswechsel_uebertrag_ohne_verfallenen_rest(self):
        """Übertrag 2027 = Rest 2026 ohne die 6 offenen Tage aus 2025 (verfallen am 31.12.2026): 30 + 10 − 4 − 6 = 30."""
        self.eigen(frist_wert(31, 12))
        self.assertEqual(stand(self.db(), 2027, date(2027, 1, 15))["uebertrag"], 30)

    def test_zu_tun_grenzen(self):
        """Frist 31.12.2026 (6 Tage offen): 18.11. 43 Tage → nichts, 19.11. 42 → gelb, 16.12. 15 → gelb, 17.12. 14 → rot, 31.12. 0 → rot."""
        self.eigen(frist_wert(31, 12))
        db = self.db()
        for heute, erwartet in ((date(2026, 11, 18), []), (date(2026, 11, 19), ["gelb"]), (date(2026, 12, 16), ["gelb"]),
                                (date(2026, 12, 17), ["rot"]), (date(2026, 12, 31), ["rot"])):
            with self.subTest(heute=heute):
                self.assertEqual([s for s, _ in hinweise(db, heute, "31.12.")], erwartet)


class Frist3009OhneAnsparen(EigenBasis):
    """Frist 30.09., Ansparen nein (ab Werk): ab 01.10. ist der offene Rest sicher weg, kein Konto, kein „Resturlaub behalten“."""

    def setUp(self):
        """Eigene Frist 30.09., Ansparen ab Werk."""
        super().setUp()
        self.eigen(frist_wert(30, 9))

    def test_30_09_noch_da_01_10_weg(self):
        """30.09.: 30 + 10 − 4 = 36; 01.10.: 6 verfallen → 30, sicher, kein Konto 2025."""
        db = self.db()
        self.assertEqual(stand(db, 2026, date(2026, 9, 30))["rest"], 36)
        st = stand(db, 2026, date(2026, 10, 1))
        self.assertEqual(st["rest"], 30)
        self.assertTrue(st["frist_vorbei"])
        self.assertTrue(st["frist_sicher"])
        self.assertEqual(st["frist_verfallen"], 6)
        self.assertIsNone(konto(st, 2025))

    def test_nicht_31_03(self):
        """01.04.2026 gilt der Rest noch (36), kein Hinweis mit 31.03."""
        db = self.db()
        self.assertEqual(stand(db, 2026, date(2026, 4, 1))["rest"], 36)
        self.assertEqual(hinweise(db, date(2026, 3, 17), "31.03."), [])

    def test_kein_resturlaub_behalten(self):
        """„Resturlaub behalten“ gibt es nicht (behalten_moeglich False); gesetzt (oder abgewiesen) ändert es nichts: 01.10. weiter 30."""
        db = self.db()
        self.assertFalse(stand(db, 2026, date(2026, 10, 1))["behalten_moeglich"])
        try:
            routen_urlaub.urlaub_speichern(db, {"jahr": 2026, BEHALTEN_SCHLUESSEL: True})
        except Fehler:
            pass
        self.assertEqual(stand(db, 2026, date(2026, 10, 1))["rest"], 30)

    def test_zu_tun_grenzen_ohne_voraussichtlich(self):
        """Frist 30.09.2026: 18.08. 43 → nichts, 19.08. 42 → gelb, 15.09. 15 → gelb, 16.09. 14 → rot. Text ohne „voraussichtlich“."""
        db = self.db()
        for heute, erwartet in ((date(2026, 8, 18), []), (date(2026, 8, 19), ["gelb"]), (date(2026, 9, 15), ["gelb"]),
                                (date(2026, 9, 16), ["rot"])):
            with self.subTest(heute=heute):
                r = hinweise(db, heute, "30.09.")
                self.assertEqual([s for s, _ in r], erwartet)
                for _, text in r:
                    self.assertNotIn("voraussichtlich", text)


class Frist3009MitAnsparen(EigenBasis):
    """Frist 30.09., Ansparen ja: wie Beamte Bayern, nur am eigenen Stichtag (Konto ab 01.10., höchstens Hälfte, absolut 15)."""

    def test_rest_wird_konto(self):
        """30.09.: 36, kein Konto; 01.10.: 10 − 4 = 6 ≤ 15 → Konto 2025 = 6, Rest 30 + 10 − 4 − 6 = 30."""
        self.eigen(frist_wert(30, 9), True)
        db = self.db()
        st = stand(db, 2026, date(2026, 9, 30))
        self.assertEqual(st["rest"], 36)
        self.assertIsNone(konto(st, 2025))
        st = stand(db, 2026, date(2026, 10, 1))
        self.assertEqual(konto(st, 2025), 6)
        self.assertEqual(st["rest"], 30)
        self.assertTrue(st["frist_ansparen"])

    def test_rest_ueber_max(self):
        """Rest 20, nichts genommen: Konto 2025 = 15 (30 / 2), 5 verfallen; Rest 2026 = 30 + 20 − 15 − 5 = 30."""
        self.eigen(frist_wert(30, 9), True)
        st = stand(self.db(20, ()), 2026, date(2026, 10, 1))
        self.assertEqual(konto(st, 2025), 15)
        self.assertEqual(st["frist_verfallen"], 5)
        self.assertEqual(st["rest"], 30)

    def test_ohne_modul_verfaellt(self):
        """Ansparen ja, Modul „angespart“ aus: 01.10. kein Konto, 6 verfallen → Rest 30."""
        self.eigen(frist_wert(30, 9), True, modul_angespart=False)
        st = stand(self.db(), 2026, date(2026, 10, 1))
        self.assertIsNone(konto(st, 2025))
        self.assertEqual(st["rest"], 30)

    def test_teilzeit_mo_mi_max_9(self):
        """Mo–Mi, Anspruch 18, Max 18 / 2 = 9. 2025 vier Tage (01.07., 02.07., 07.07., 08.07.) → Rest 14.
        30.09.2026: 18 + 14 = 32; 01.10.2026: Konto 2025 = 9, 5 verfallen, Rest 18."""
        self.eigen(frist_wert(30, 9), True)
        konfig.aendern({"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24, "urlaub_tage": 18}, "rueckwirkend")
        db = frisch()
        urlaub(db, [date(2025, 7, 1), date(2025, 7, 2), date(2025, 7, 7), date(2025, 7, 8)])
        self.assertEqual(stand(db, 2026, date(2026, 9, 30))["rest"], 32)
        st = stand(db, 2026, date(2026, 10, 1))
        self.assertEqual(konto(st, 2025), 9)
        self.assertEqual(st["rest"], 18)

    def test_zusatzurlaub_zaehlt_nicht_zum_maximum(self):
        """Erholungsurlaub 20, Zusatzurlaub eigen 10 (Anspruch 30). 2025 vier Tage (aus dem Zusatz) → Rest 26 (Zusatz 6, Erholung 20).
        30.09.2026: 30 + 26 = 56; 01.10.: Konto 2025 = 20 / 2 = 10 (nicht 15), 16 verfallen (6 Zusatz + 10 Erholung), Rest 30."""
        self.eigen(frist_wert(30, 9), True)
        konfig.aendern({"urlaub_tage": 20, "zusatzurlaub_art": "eigen", "zusatzurlaub_tage": 10}, "rueckwirkend")
        db = frisch()
        urlaub(db, [date(2025, 7, 1), date(2025, 7, 2), date(2025, 7, 3), date(2025, 7, 4)])
        self.assertEqual(stand(db, 2026, date(2026, 9, 30))["rest"], 56)
        st = stand(db, 2026, date(2026, 10, 1))
        self.assertEqual(konto(st, 2025), 10)
        self.assertEqual(st["rest"], 30)

    def test_buchen_erst_nach_der_frist(self):
        """Konto 2025 (10 Tage, Rest 10, nichts genommen) erst ab 01.10. buchbar; ein Konto 2024 (3 Tage von Hand) geht vorher.
        30.09. mit Konto 2025 → Fehler; 30.09. ohne Wahl → 2024; 01.10. mit 2025 → gebucht."""
        self.eigen(frist_wert(30, 9), True)
        db = self.db(10, ())
        db.konto_setzen(2024, 3)
        with heute_ist(date(2026, 10, 15)):
            with self.assertRaises(Fehler):
                routen_zeiten.tag_speichern(db, {"datum": "2026-09-30", "art": "angespart", "konto": 2025})
            routen_zeiten.tag_speichern(db, {"datum": "2026-09-30", "art": "angespart"})
            routen_zeiten.tag_speichern(db, {"datum": "2026-10-01", "art": "angespart", "konto": 2025})
        konten = {t.datum: t.konto for t in db.tage(2026) if t.art == "angespart"}
        self.assertEqual(konten, {date(2026, 9, 30): 2024, date(2026, 10, 1): 2025})


class Frist0101(EigenBasis):
    """Frist 01.01.: der Rest gilt nur am Neujahrstag."""

    def test_nur_neujahr(self):
        """Rest 10, 2026 nichts genommen: 01.01. 40; 02.01. 10 verfallen → 30."""
        self.eigen(frist_wert(1, 1))
        db = self.db(10, ())
        self.assertEqual(stand(db, 2026, date(2026, 1, 1))["rest"], 40)
        self.assertEqual(stand(db, 2026, date(2026, 1, 2))["rest"], 30)


class Regelwechsel(EigenBasis):
    """Es gilt der Wert am 01.01. des Urlaubsjahres (wie bei Angestellten/Beamten Bayern)."""

    def test_eigen_erst_ab_maerz_2026_gilt_2026_noch_angestellt(self):
        """Eigene Frist 31.12. ab 01.03.2026: für 2026 gilt am 01.01. „angestellt“ → 01.04.2026 Rest 30 (voraussichtlich, nicht sicher)."""
        konfig.aendern({DIENST_SCHLUESSEL: DIENST_EIGEN, FRIST_SCHLUESSEL: frist_wert(31, 12)}, "ab_datum", "2026-03-01")
        st = stand(self.db(), 2026, date(2026, 4, 1))
        self.assertEqual(st["frist"], "2026-03-31")
        self.assertEqual(st["rest"], 30)
        self.assertFalse(st["frist_sicher"])

    def test_frist_im_jahr_geaendert(self):
        """Eigene Frist 30.09. rückwirkend, ab 01.06.2026 31.12.: 2026 bleibt 30.09. → 01.10.2026 Rest 30; 2027 gilt 31.12."""
        self.eigen(frist_wert(30, 9))
        konfig.aendern({FRIST_SCHLUESSEL: frist_wert(31, 12)}, "ab_datum", "2026-06-01")
        db = self.db()
        st = stand(db, 2026, date(2026, 10, 1))
        self.assertEqual(st["frist"], "2026-09-30")
        self.assertEqual(st["rest"], 30)
        self.assertEqual(stand(db, 2027, date(2027, 10, 1))["frist"], "2027-12-31")


class AndereUnveraendert(EigenBasis):
    """Frist und Ansparen wirken nur bei „Eigene Frist“: Angestellte und Beamte Bayern rechnen wie bisher."""

    def setUp(self):
        """Frist 30.09. und Ansparen ja gesetzt, Dienstverhältnis bleibt wie gewählt."""
        super().setUp()
        konfig.aendern({FRIST_SCHLUESSEL: frist_wert(30, 9), ANSPAREN_SCHLUESSEL: True}, "rueckwirkend")

    def test_angestellte_31_03_voraussichtlich(self):
        """Angestellte: 01.04.2026 Rest 30, Frist 31.03., nicht sicher, kein Konto."""
        st = stand(self.db(), 2026, date(2026, 4, 1))
        self.assertEqual(st["frist"], "2026-03-31")
        self.assertEqual(st["rest"], 30)
        self.assertFalse(st["frist_sicher"])
        self.assertIsNone(konto(st, 2025))

    def test_beamte_by_30_06_konto(self):
        """Beamte Bayern: 01.07.2026 Konto 2025 = 6, Rest 30, Frist 30.06."""
        konfig.aendern({DIENST_SCHLUESSEL: BEAMTE_BY}, "rueckwirkend")
        st = stand(self.db(), 2026, date(2026, 7, 1))
        self.assertEqual(st["frist"], "2026-06-30")
        self.assertEqual(konto(st, 2025), 6)
        self.assertEqual(st["rest"], 30)


class Kappung(EigenBasis):
    """Kappung der Gleitzeit: bei „Eigene Frist“ ab Werk aus (wie Angestellte), selbst einschaltbar."""

    def test_ab_werk_aus(self):
        """Eigene Frist, Kappung ab Werk („dienst“): aus; zum Vergleich Beamte Bayern: an."""
        self.eigen()
        self.assertFalse(konfig.kappung_an(konfig.fuer(date(2027, 1, 1))))
        konfig.aendern({DIENST_SCHLUESSEL: BEAMTE_BY}, "rueckwirkend")
        self.assertTrue(konfig.kappung_an(konfig.fuer(date(2027, 1, 1))))

    def test_selbst_einschaltbar(self):
        """Eigene Frist mit Kappung „an“: an."""
        self.eigen()
        konfig.aendern({"gleitzeit_kappung": "an"}, "rueckwirkend")
        self.assertTrue(konfig.kappung_an(konfig.fuer(date(2027, 1, 1))))


class Oberflaeche(unittest.TestCase):
    """Hilfe-Abschnitt resturlaub nennt die eigene Frist; Design-Zustand für die Wahl ist angelegt."""

    def test_hilfe_nennt_eigene_frist(self):
        """Hilfe (app/web/seiten/hilfe.js), Abschnitt resturlaub: „Eigene Frist“."""
        text = (WURZEL / "app" / "web" / "seiten" / "hilfe.js").read_text(encoding="utf-8")
        zeile = next(z for z in text.splitlines() if z.strip().startswith("resturlaub: {"))
        self.assertIn("Eigene Frist", zeile)

    def test_design_zustand(self):
        """Zustand einstellungen/regeln-dienstverhaeltnis-eigen in werkzeuge/pruefen/zustaende/einstellungen.mjs."""
        text = (WURZEL / "werkzeuge" / "pruefen" / "zustaende" / "einstellungen.mjs").read_text(encoding="utf-8")
        self.assertIn(f'"{DESIGN_ZUSTAND}"', text)


if __name__ == "__main__":
    unittest.main()
