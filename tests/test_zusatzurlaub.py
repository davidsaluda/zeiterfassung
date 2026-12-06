# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zusatzurlaub (Auftrag vom 23.11.2026): Regel zusatzurlaub_art/zusatzurlaub_tage, Rechnung nach § 208 SGB IX (kern.urlaub.zusatz_schwer),
Jahresanspruch inkl. Zusatz in bericht.urlaub_stand, Übertrag, Verbrauch (Zusatz vor Erholung) und die Teilung an der Frist für das Ansparen
(ur.frist_offen_teilen; eingehängt wird sie im Zweig fix/ansparen). Grenzfälle: Jahreswechsel, Schaltjahr, Teilzeit und Elternzeit, 0 Tage."""
import json
import os
import unittest
from datetime import date

from daten import demo, konfig
from kern import bericht
from kern import urlaub as ur
from kern.regeln import Abschnitt
from tests.vorlage import frisch

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "web")
SCHWER, EIGEN, KEINER = konfig.ZUSATZ_SCHWER, konfig.ZUSATZ_EIGEN, konfig.ZUSATZ_KEINER


def lesen(name: str) -> str:
    """Quelltext einer Datei der Oberfläche."""
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


class Basis(unittest.TestCase):
    """Regeln ab Werk vor und nach jedem Test."""

    def setUp(self):
        """Regeln zurücksetzen (auch nach dem Test)."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def schwer(self, ab: str = None, bis_ausschliesslich: str = None) -> None:
        """Schwerbehinderung rückwirkend oder ab einem Datum, wahlweise bis zum Vortag von bis_ausschliesslich."""
        konfig.aendern({"zusatzurlaub_art": SCHWER}, "ab_datum" if ab else "rueckwirkend", ab)
        if bis_ausschliesslich:
            konfig.aendern({"zusatzurlaub_art": KEINER}, "ab_datum", bis_ausschliesslich)


class Rechnung(unittest.TestCase):
    """Reine Rechnung nach § 208 SGB IX: 5 Tage bei 5-Tage-Woche, 1/12 je vollem Monat, ab 0,5 aufrunden."""

    def test_zusatz_schwer(self):
        """Ganzes Jahr 5 → 5; 3-Tage-Woche → 3; 6 Monate → 2,5 → 3; jeder Bruchteil aufgerundet (Entscheidung des Entwicklers 23.11.2026):
        10 Monate → 4,17 → 5; 1 Monat → 0,42 → 1; 3-Tage-Woche 9 Monate → 2,25 → 3; kein Monat → 0. Wechsel der Woche: die günstigste zählt
        (5, 5, 3, 3 … → 5 · 12/12 = 5); Monate mit 0 Tagen (Elternzeit) kürzen nicht noch einmal."""
        for monate, erwartet in (([5] * 12, 5), ([3] * 12, 3), ([5] * 6, 3), ([5] * 10, 5), ([5], 1), ([], 0), ([5] * 9, 4), ([6] * 12, 6),
                                 ([3] * 9, 3), ([5] * 6 + [3] * 6, 5), ([0] * 6 + [5] * 6, 5), ([0] * 12, 0)):
            with self.subTest(monate=monate):
                self.assertEqual(ur.zusatz_schwer(monate), erwartet)

    def test_zusatz_im_rest(self):
        """Übrig bleibt zuerst Erholungsurlaub: Rest 32 bei Erholung 30, Zusatz 5 → 2; Rest 8 → 0; Rest 40 (mit altem Übertrag) → 5."""
        self.assertEqual(ur.zusatz_im_rest(32, 30, 5), 2)
        self.assertEqual(ur.zusatz_im_rest(8, 30, 5), 0)
        self.assertEqual(ur.zusatz_im_rest(40, 30, 5), 5)
        self.assertEqual(ur.zusatz_im_rest(0, 30, 0), 0)

    def test_frist_offen_teilen_wie_die_gegentests(self):
        """Die vier Fälle aus test_gegen_zusatzurlaub.BeamteAnsparen, ohne den Ansparen-Zweig: angespart = min(Teil aus Erholung, Hälfte der
        Erholung, 15), der Rest (inkl. Zusatz) verfällt. Rest 8 (Zusatz 0) → 8; Rest 32 (Zusatz 2) → 15; Erholung 20, Rest 25 (Zusatz 5) → 10;
        Erholung 18, Rest 21 (Zusatz 3) → 9."""
        for rest, erholung, zusatz, konto in ((8, 30, 5, 8), (32, 30, 5, 15), (25, 20, 5, 10), (21, 18, 3, 9)):
            with self.subTest(rest=rest):
                aus_erholung, aus_zusatz = ur.frist_offen_teilen(rest, ur.zusatz_im_rest(rest, erholung, zusatz), 0)
                self.assertEqual(aus_erholung + aus_zusatz, rest)
                self.assertEqual(min(aus_erholung, erholung / 2, ur.ANSPAR_MAX), konto)

    def test_frist_offen_teilen_bis_zur_frist_genommen(self):
        """Bis zur Frist genommener Urlaub verbraucht zuerst den Zusatz im Übertrag: Übertrag 10 (Zusatz 4), 3 genommen → (6, 1); 12 genommen → (0, 0)."""
        self.assertEqual(ur.frist_offen_teilen(10, 4, 3), (6, 1))
        self.assertEqual(ur.frist_offen_teilen(10, 4, 12), (0, 0))
        self.assertEqual(ur.frist_offen_teilen(10, 0, 0), (10, 0))


class Regel(Basis):
    """Die Regel in konfig: Prüfung, Vorgabe, Zeitabhängigkeit."""

    def test_vorgabe_keiner_und_null(self):
        """Ab Werk keiner Zusatzurlaub: Jahresanspruch wie bisher, Feld 0."""
        st = bericht.urlaub_stand(frisch(), 2026)
        self.assertEqual((st["anspruch"], st["erholung"], st["zusatzurlaub"]), (30, 30, 0))

    def test_falsche_art_abgelehnt_gespeicherte_uebersprungen(self):
        """Eine unbekannte Art lehnt die Eingabe ab; aus Datenbank oder Sync (neuere Fassung) gilt die Vorgabe, die anderen Regeln bleiben."""
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"zusatzurlaub_art": "kur"})
        self.assertEqual(konfig.pruefen({"zusatzurlaub_art": "kur", "urlaub_tage": 28}, gespeichert=True), {"urlaub_tage": 28})
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"zusatzurlaub_tage": "drei"})

    def test_eigener_wert_null_tage(self):
        """Eigener Wert 0: kein Zusatzurlaub (Grenzfall 0)."""
        konfig.aendern({"zusatzurlaub_art": EIGEN, "zusatzurlaub_tage": 0}, "rueckwirkend")
        self.assertEqual(bericht.zusatzurlaub(frisch(), 2026), 0)

    def test_eigener_wert_nur_bei_art_eigen(self):
        """zusatzurlaub_tage zählt nur bei Art „eigen“ (bei „keiner“ bleibt die Zahl gespeichert, wirkt aber nicht)."""
        konfig.aendern({"zusatzurlaub_art": KEINER, "zusatzurlaub_tage": 7}, "rueckwirkend")
        self.assertEqual(bericht.zusatzurlaub(frisch(), 2026), 0)


class Zeitraum(Basis):
    """Beginn und Ende im Jahr, Jahreswechsel, Schaltjahr, Teilzeit und Elternzeit."""

    def test_jahreswechsel(self):
        """Beginn 01.12.2026: 2026 nur Dezember → 5/12 = 0,42 → aufgerundet 1 (Entscheidung des Entwicklers 23.11.2026); 2027 ganz → 5."""
        self.schwer("2026-12-01")
        db = frisch()
        self.assertEqual((bericht.zusatzurlaub(db, 2026), bericht.zusatzurlaub(db, 2027)), (1, 5))

    def test_schaltjahr_februar_voll(self):
        """Schaltjahr 2028: Februar bis August (bis 31.08.) = 7 volle Monate, der 29.02. gehört dazu → 35/12 = 2,92 → 3."""
        self.schwer("2028-02-01", "2028-09-01")
        self.assertEqual(bericht.zusatzurlaub(frisch(), 2028), 3)

    def test_ende_am_28_02_im_schaltjahr_ist_kein_voller_monat(self):
        """Ende am 28.02.2028 (ab 29.02. keiner): Februar nicht voll, nur Januar → 0,42 → aufgerundet 1 (Entscheidung des Entwicklers 23.11.2026)."""
        self.schwer(bis_ausschliesslich="2028-02-29")
        self.assertEqual(bericht.zusatzurlaub(frisch(), 2028), 1)

    def test_teilzeit_abschnitt(self):
        """Teilzeit Mo–Mi das ganze Jahr 2026 (Abschnitt): 5 · 3/5 = 3."""
        self.schwer()
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi"))
        self.assertEqual(bericht.zusatzurlaub(db, 2026), 3)

    def test_wechsel_im_jahr_zaehlt_die_guenstigere_woche(self):
        """Teilzeit Mo–Mi ab 15.07.2026: Januar bis Juli 5, August bis Dezember 3; die günstigere Woche zählt (Entscheidung des Entwicklers 23.11.2026) → 5."""
        self.schwer()
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2026, 7, 15), date(2026, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi"))
        self.assertEqual(bericht.zusatzurlaub(db, 2026), 5)

    def test_elternzeit_kuerzt_nicht_noch_einmal(self):
        """Elternzeit (0 h, keine Arbeitstage) Januar bis Juni 2026, Schwerbehinderung das ganze Jahr: keine doppelte Kürzung
        (§ 208 Abs. 2 S. 3, Entscheidung des Entwicklers 23.11.2026) → 5."""
        self.schwer()
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 6, 30), 0.0, "elternzeit", ""))
        self.assertEqual(bericht.zusatzurlaub(db, 2026), 5)

    def test_eigener_wert_beginn_im_jahr_ohne_zwoelftel(self):
        """Eigener Wert 6 ab 01.03.2027 (künftiges Jahr): gilt für 2027 ganz, ohne Zwölftel (Entscheidung des Entwicklers 23.11.2026); 2026 noch 0."""
        konfig.aendern({"zusatzurlaub_art": EIGEN, "zusatzurlaub_tage": 6}, "ab_datum", "2027-03-01")
        db = frisch()
        self.assertEqual((bericht.zusatzurlaub(db, 2026), bericht.zusatzurlaub(db, 2027), bericht.zusatzurlaub(db, 2028)), (0, 6, 6))


class Stand(Basis):
    """Jahresanspruch, Rest und Übertrag in bericht.urlaub_stand."""

    def test_rest_und_verlauf_mit_zusatz(self):
        """Schwerbehinderung: Anspruch 35, Erholung 30, davon Zusatz 5; 2 Tage genommen → Rest 33, Monatsverlauf endet bei 33."""
        self.schwer()
        db = frisch()
        for d in (date(2026, 7, 6), date(2026, 7, 7)):
            db.tag_setzen(d, 0, 0, "urlaub", "")
        st = bericht.urlaub_stand(db, 2026)
        self.assertEqual((st["anspruch"], st["erholung"], st["zusatzurlaub"], st["rest"]), (35, 30, 5, 33))
        self.assertEqual(st["verlauf"][-1]["rest_nach"], 33)

    def test_uebertrag_mit_zusatz_vor_den_fristen(self):
        """Jahre vor den Fristen (2023 → 2024): 2023 ein Tag genommen (zuerst Zusatz) → Rest 34 geht ganz ins Jahr 2024, davon Zusatz 4."""
        self.schwer()
        db = frisch()
        db.tag_setzen(date(2023, 3, 1), 0, 0, "urlaub", "")             # erstes Jahr mit Einträgen: 2023, Rest 34
        st = bericht.urlaub_stand(db, 2024)
        self.assertEqual((st["uebertrag"], st["anspruch"], st["rest"]), (34, 35, 69))
        self.assertEqual(bericht.zusatz_im_uebertrag(db, 2024, st["uebertrag"]), 4)

    def test_eigener_wert_im_jahr(self):
        """Eigener Wert 10 gilt für das ganze Jahr (wie Gleittage, Regel des Jahres)."""
        konfig.aendern({"zusatzurlaub_art": EIGEN, "zusatzurlaub_tage": 10}, "rueckwirkend")
        self.assertEqual(bericht.urlaub_stand(frisch(), 2026)["anspruch"], 40)

    def test_gespeicherter_anspruch_bleibt_erholung(self):
        """Der gespeicherte Jahresanspruch bleibt der Erholungsurlaub: Wer „erholung“ zurückschreibt (wie die Seite Urlaub), stapelt den Zusatz nicht."""
        self.schwer()
        db = frisch()
        for _ in range(2):
            st = bericht.urlaub_stand(db, 2026)
            db.jahr_setzen(2026, st["erholung"], [])
        self.assertEqual((db.jahr_einstellung(2026)["anspruch"], bericht.urlaub_stand(db, 2026)["anspruch"]), (30, 35))


class Oberflaeche(Basis):
    """Oberfläche und Demo."""

    def test_oberflaeche_schickt_den_erholungsurlaub(self):
        """PUT /api/urlaub bekommt den Erholungsurlaub (Feld erholung), nie den Anspruch inkl. Zusatz (sonst wächst er bei jedem Speichern)."""
        for name in ("seiten/urlaub.js", "seiten/einstellungen_arbeitszeit.js"):
            with self.subTest(name):
                self.assertNotIn("anspruch: u.anspruch", lesen(name))
        self.assertIn("anspruch: u.erholung", lesen("seiten/urlaub.js"))

    def test_namen_wie_im_server(self):
        """Die Namen der Arten in grundlage.js sind dieselben wie konfig.ZUSATZURLAUB_ARTEN."""
        namen = json.loads(lesen("grundlage.js").split("const ZUSATZURLAUB_ARTEN = ")[1].split(";")[0])
        self.assertEqual(namen, konfig.ZUSATZURLAUB_ARTEN)

    def test_demo_limit_mit_zusatz_nur_wenn_das_profil_ihn_hat(self):
        """Die Demo nimmt höchstens Anspruch plus Zusatzurlaub; ohne Zusatzurlaub im Profil bleibt es beim Erholungsurlaub."""
        db = frisch()
        self.assertEqual(demo._jahreslimit(db, "urlaub", 2031), 30)
        konfig.aendern({"zusatzurlaub_art": EIGEN, "zusatzurlaub_tage": 3}, "rueckwirkend")
        self.assertEqual(demo._jahreslimit(db, "urlaub", 2031), 33)


if __name__ == "__main__":
    unittest.main()
