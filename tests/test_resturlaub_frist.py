# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Frist für den Resturlaub des Vorjahres (Auftrag 23.11.2026): ab Urlaubsjahr 2025 (erste Frist 2026). Beamte Bayern: nutzbar bis 30.06.,
danach automatisch angespart (höchstens die Hälfte des Vorjahresanspruchs, höchstens 15), der Rest verfällt. Sonst (Angestellte):
bis 31.03., danach verfällt er voraussichtlich, außer „Resturlaub behalten“. Alle Werte von Hand gerechnet."""
import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

from daten import konfig, sync
from daten.db import Db, SYNC_META, meta_eintrag_gueltig
from kern import bericht, planung, zutun
from kern import urlaub as ur
from kern.regeln import Abschnitt
from routen.eingabe import Fehler
from routen.routen_zeiten import tag_speichern
from tests.test_gegen_eigenfrist import EigenBasis, hinweise
from tests.test_gegen_resturlaub import heute_ist

BEAMTE = {"dienstverhaeltnis": "beamte_by"}
ANGESTELLT = {"dienstverhaeltnis": "angestellt"}


def am(tag: date):
    """Friert date.today() in bericht ein (der Stand hängt ab der Frist vom Tag ab)."""
    class Fest(date):
        """date mit festem today()."""
        @classmethod
        def today(cls):
            """Der eingefrorene Tag."""
            return cls(tag.year, tag.month, tag.day)
    return mock.patch.object(bericht, "date", Fest)


def _werktage(von: date, n: int) -> list:
    """Die ersten n Wochentage Mo–Fr ab von."""
    r, d = [], von
    while len(r) < n:
        if d.weekday() < 5:
            r.append(d)
        d += timedelta(days=1)
    return r


class Grundlage(unittest.TestCase):
    """2025: 10 Tage Urlaub, also 20 Tage Rest (Übertrag nach 2026). 2026: Urlaub am 29.06., 30.06. und 01.07."""

    def setUp(self):
        """Legt eine Datenbank mit 10 Urlaubstagen im Januar 2025 und Urlaub vom 29.06. bis 01.07.2026 an."""
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))
        for d in _werktage(date(2025, 1, 13), 10):
            self.db.tag_setzen(d, 0, 0, "urlaub", "")
        for d in (date(2026, 6, 29), date(2026, 6, 30), date(2026, 7, 1)):
            self.db.tag_setzen(d, 0, 0, "urlaub", "")

    def stand(self, j=2026):
        """Liefert den Urlaubsstand des Jahres."""
        return bericht.urlaub_stand(self.db, j)


class Rechnung(unittest.TestCase):
    """Die reine Rechnung in urlaub.py."""

    def test_verteilung(self):
        self.assertEqual(ur.frist_verfall(20, 2, 30, 0, True), (18, 15, 3))          # Rest > Höchstwert: 3 verfallen
        self.assertEqual(ur.frist_verfall(15, 0, 30, 0, True), (15, 15, 0))          # Rest genau = Höchstwert
        self.assertEqual(ur.frist_verfall(20, 0, 18, 0, True), (20, 9, 11))          # 3-Tage-Woche: Anspruch 18, höchstens 9
        self.assertEqual(ur.frist_verfall(20, 0, 25, 0, True), (20, 12, 8))          # Grenze in ganzen Tagen (12,5 abgerundet, halbe Tage gibt es nicht)
        self.assertEqual(ur.frist_verfall(20, 0, 27, 0, True), (20, 13, 7))
        self.assertEqual(ur.frist_verfall(20, 0, 25, 5, True), (20, 7, 13))          # Konto von Hand zählt auf die abgerundete Grenze
        self.assertEqual(ur.frist_verfall(24, 0, 25, 0, True), (24, 12, 12))         # Beispiel aus der Prüfung: kein Konto mit 12,5
        self.assertEqual(ur.frist_verfall(7.5, 0, 30, 0, True), (7.5, 7, 0.5))       # halber Übertrag: das Konto bleibt ganz, der halbe Tag verfällt
        self.assertEqual(ur.frist_verfall(20, 0, 30, 2.5, True), (20, 12.5, 7.5))    # Konto von Hand 2,5: zusammen ganze 15
        self.assertEqual(ur.frist_verfall(7.5, 0, 30, 2.5, True), (7.5, 7.5, 0))     # zusammen 10
        self.assertEqual(ur.frist_verfall(0.5, 0, 30, 0, True), (0.5, 0, 0.5))
        self.assertEqual(ur.frist_verfall(20, 0, 40, 0, True), (20, 15, 5))          # nie über ANSPAR_MAX
        self.assertEqual(ur.frist_verfall(20, 0, 30, 5, True), (20, 10, 10))         # Konto von Hand zählt auf den Höchstwert
        self.assertEqual(ur.frist_verfall(20, 0, 30, 20, True), (20, 0, 20))
        self.assertEqual(ur.frist_verfall(20, 25, 30, 0, True), (0, 0, 0))           # mehr genommen als übertragen
        self.assertEqual(ur.frist_verfall(0, 0, 30, 0, True), (0, 0, 0))             # Rest 0
        self.assertEqual(ur.frist_verfall(20, 2, 30, 0, False), (18, 0, 18))         # ohne Ansparen verfällt alles

    def test_frist(self):
        self.assertEqual(ur.frist(2026, True), date(2026, 6, 30))
        self.assertEqual(ur.frist(2028, False), date(2028, 3, 31))                   # Schaltjahr ändert nichts

    def test_buchbar_erst_nach_der_frist(self):
        k = [ur.Konto(2025, 15, zuschlag=15, zuschlag_ab=date(2026, 7, 1))]
        self.assertEqual(ur.buchbar(k, date(2026, 6, 30), {}), {})
        self.assertEqual(ur.buchbar(k, date(2026, 7, 1), {}), {2025: 15})
        gemischt = [ur.Konto(2025, 12, zuschlag=7, zuschlag_ab=date(2026, 7, 1))]   # 5 von Hand, 7 automatisch
        self.assertEqual(ur.buchbar(gemischt, date(2026, 3, 2), {2025: 2}), {2025: 3})
        self.assertEqual(ur.buchbar(gemischt, date(2026, 8, 3), {2025: 2}), {2025: 10})


class BeamteBayern(Grundlage):
    """Prüft die Frist für Resturlaub bei Beamten in Bayern (Verfall nach dem 30.06.), auch mit Teilzeit, Elternzeit und Zu-tun-Hinweisen."""
    def setUp(self):
        """Legt die Grundlage an und stellt das Dienstverhältnis auf Beamte Bayern."""
        super().setUp()
        konfig.setzen(BEAMTE)

    def test_stand_2026(self):
        u = self.stand()
        self.assertEqual((u["uebertrag"], u["genommen"]), (20.0, 3))
        self.assertEqual((u["frist"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["frist_sicher"]), ("2026-06-30", 18, 15, 3, True))
        self.assertEqual(u["rest"], 29)                       # 30 + 20 − 18 (am 30.06. weg) − 3
        self.assertEqual(u["verlauf"][5]["rest_nach"], 30)     # Juni: 50 − 2 genommen − 18 weg
        self.assertEqual(u["verlauf"][6]["rest_nach"], 29)
        self.assertEqual(self.stand(2027)["uebertrag"], 29)    # verfallener Rest wandert nicht weiter
        k = next(k for k in u["konten"] if k["herkunft"] == 2025)
        self.assertEqual((k["tage"], k["rest"], k["automatisch"], k["automatisch_ab"], k["nutzbar"]), (15, 15, 15, "2026-07-01", True))
        self.assertEqual(self.db.konten(), [])                # abgeleitet, nichts gespeichert (kein Doppel im Sync)

    def test_grenze_30_06_und_01_07(self):
        self.db.tag_setzen(date(2026, 6, 30), 480, 0, "", "")      # 30.06. gearbeitet: der Tag zählt nicht mehr vor der Frist
        self.assertEqual(self.stand()["frist_offen"], 19)
        self.db.tag_setzen(date(2026, 7, 1), 480, 0, "", "")       # 01.07. zählt nie vor der Frist
        self.assertEqual(self.stand()["frist_offen"], 19)

    def test_vor_2026_keine_frist(self):
        self.db.tag_setzen(date(2024, 3, 4), 480, 0, "", "")
        u = self.stand(2025)
        self.assertEqual((u["frist"], u["frist_offen"], u["rest"]), ("", 0, 50))      # Übertrag 30 aus 2024 bleibt ohne Frist

    def test_teilzeit_vorjahr(self):
        self.db.jahr_setzen(2025, 18, [])                         # Rest 2025: 8
        self.db.uebertrag_setzen(2026, 12)                        # von Hand: bleibt maßgeblich
        u = self.stand()
        self.assertEqual((u["frist_offen"], u["frist_angespart"], u["frist_verfallen"]), (10, 9, 1))

    def test_elternzeit_im_vorjahr_haelfte_vom_gespeicherten_anspruch(self):
        self.db.abschnitt_speichern(Abschnitt(date(2025, 7, 1), date(2025, 12, 31), 0.0, "elternzeit", ""))
        self.db.jahr_setzen(2025, 16, [])                         # gekürzter Anspruch: von Hand eingetragen
        self.db.uebertrag_setzen(2026, 10)
        self.assertEqual(self.stand()["frist_angespart"], 8)

    def test_rest_vorjahr_negativ(self):
        for d in _werktage(date(2025, 3, 3), 25):                 # 35 genommen bei 30 Anspruch
            self.db.tag_setzen(d, 0, 0, "urlaub", "")
        u = self.stand()
        self.assertEqual((u["uebertrag"], u["frist_offen"], u["rest"]), (0.0, 0, 27))
        self.assertFalse(any(k["herkunft"] == 2025 for k in u["konten"]))

    def test_handkonto_2025_zaehlt_auf_den_hoechstwert(self):
        self.db.konto_setzen(2025, 5)
        self.db.uebertrag_setzen(2026, 15)                       # Januar-Ansparen: 20 − 5
        u = self.stand()
        self.assertEqual((u["frist_offen"], u["frist_angespart"], u["frist_verfallen"]), (13, 10, 3))
        k = next(k for k in u["konten"] if k["herkunft"] == 2025)
        self.assertEqual((k["tage"], k["automatisch"], k["von_hand"]), (15, 10, 5))
        self.db.konto_setzen(2025, 8)                            # von Hand geändert: kein Doppel
        self.assertEqual(next(k for k in self.stand()["konten"] if k["herkunft"] == 2025)["tage"], 15)

    def test_modul_aus_verfaellt_alles(self):
        konfig.setzen({"module_aus": ["angespart"]})
        u = self.stand()
        self.assertEqual((u["frist"], u["frist_angespart"], u["frist_verfallen"]), ("2026-06-30", 0, 18))
        self.assertFalse(any(k["herkunft"] == 2025 for k in u["konten"]))

    def test_buchen_vor_dem_01_07_abgelehnt(self):
        with self.assertRaises(Fehler) as f:
            tag_speichern(self.db, {"datum": "2026-06-26", "art": "angespart"})
        self.assertIn("01.07.2026", str(f.exception))
        r = tag_speichern(self.db, {"datum": "2026-07-02", "art": "angespart"})
        self.assertEqual(next(t for t in self.db.tage(2026) if t.datum == date(2026, 7, 2)).konto, 2025)
        self.assertTrue(r)

    def test_planung_vor_dem_01_07_ohne_konto(self):
        v = planung.vorschau(self.db, "angespart", date(2026, 6, 25), date(2026, 7, 3), heute=date(2026, 6, 1))
        self.assertTrue(v["gesperrt"])
        v = planung.vorschau(self.db, "angespart", date(2026, 7, 6), date(2026, 7, 10), heute=date(2026, 6, 1))
        self.assertFalse(v["gesperrt"])

    def test_zutun_vor_und_nach_der_frist(self):
        def hinweise(heute):
            """Liefert die Zu-tun-Einträge zum Resturlaub am Tag heute."""
            return [e for e in zutun.eintraege(self.db, heute, {}) if e["id"].startswith("resturlaub")]
        self.assertEqual(hinweise(date(2026, 5, 18)), [])                     # 43 Tage vorher
        e = hinweise(date(2026, 5, 19))[0]                                    # 42 Tage vorher
        self.assertEqual((e["id"], e["stufe"]), ("resturlaub-frist-2025", "gelb"))   # Jahr in der Kennung: Abhaken gilt nicht für 2027
        self.assertEqual(e["text"], "Resturlaub 2025: noch 18 Tage bis 30.06. Danach werden 15 angespart, 3 verfallen.")
        self.assertEqual(hinweise(date(2026, 6, 16))[0]["stufe"], "rot")     # 14 Tage vorher
        self.assertEqual(hinweise(date(2026, 6, 30))[0]["stufe"], "rot")
        e = hinweise(date(2026, 7, 1))[0]
        self.assertEqual((e["id"], e["stufe"], e["text"]), ("resturlaub-2025", "info", "15 Tage aus 2025 angespart, 3 verfallen."))
        self.assertEqual(hinweise(date(2027, 1, 10)), [])

    def test_zutun_auch_ohne_verfall_ab_14_tagen_rot(self):
        """Alles würde angespart (offen 8 ≤ 15): trotzdem ab 14 Tagen rot, der Resturlaub ist danach weg (Spezifikation)."""
        self.db.uebertrag_setzen(2026, 10)
        def stufen(heute):
            """Liefert die Stufen des Zu-tun-Eintrags zur Resturlaub-Frist 2025 am Tag heute."""
            return [e["stufe"] for e in zutun.eintraege(self.db, heute, {}) if e["id"] == "resturlaub-frist-2025"]
        self.assertEqual(stufen(date(2026, 6, 1)), ["gelb"])
        self.assertEqual(stufen(date(2026, 6, 20)), ["rot"])
        e = [e for e in zutun.eintraege(self.db, date(2026, 6, 1), {}) if e["id"] == "resturlaub-frist-2025"][0]
        self.assertEqual(e["text"], "Resturlaub 2025: noch 8 Tage bis 30.06. Danach werden sie angespart.")

    def test_vor_der_frist_rest_ganz_und_kein_zuschlag(self):
        """Am Fristtag: Rest 30 + 20 − 3 = 47, Konto 2025 nicht angezeigt, frist_vorbei falsch; am 01.07. 29 und Konto 15."""
        with am(date(2026, 6, 30)):
            u = self.stand()
        self.assertEqual((u["rest"], u["frist_vorbei"], u["verlauf"][5]["rest_nach"]), (47, False, 48))
        self.assertFalse(any(k["herkunft"] == 2025 for k in u["konten"]))
        with am(date(2026, 7, 1)):
            u = self.stand()
        self.assertEqual((u["rest"], u["frist_vorbei"]), (29, True))
        self.assertEqual(next(k for k in u["konten"] if k["herkunft"] == 2025)["tage"], 15)

    def test_regel_ab_datum_mitten_im_jahr(self):
        """Dienstverhältnis zählt am 01.01. des Urlaubsjahres: Wechsel zu „angestellt“ ab 01.05.2026 ändert die Frist 2026 nicht."""
        konfig.aendern(ANGESTELLT, "ab_datum", "2026-05-01")
        self.assertEqual(self.stand()["frist"], "2026-06-30")
        self.assertEqual(self.stand(2027)["frist"], "2027-03-31")

    def test_kein_ansparen_von_hand_mehr(self):
        for d in _werktage(date(2026, 9, 1), 3):
            self.db.tag_setzen(d, 0, 0, "urlaub", "")
        jw = zutun.jahreswechsel(self.db, date(2027, 1, 5), {})
        self.assertNotIn("ansparen", [s["id"] for s in (jw or {}).get("schritte", [])])
        with self.assertRaises(zutun.AnsparFehler):
            zutun.jahreswechsel_ansparen(self.db, date(2027, 1, 5), 3)


class Angestellte(Grundlage):
    """Prüft die Frist für Resturlaub bei Angestellten (31.03.) und das Behalten des Resturlaubs samt Speichern und Synchronisierung."""
    def test_frist_31_03_voraussichtlich(self):
        u = self.stand()
        self.assertEqual((u["frist"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["frist_sicher"]), ("2026-03-31", 20, 0, 20, False))
        self.assertEqual(u["rest"], 27)
        self.assertEqual(u["verlauf"][2]["rest_nach"], 30)

    def test_behalten(self):
        self.db.meta_setzen("resturlaub_behalten_2026", "1")
        u = self.stand()
        self.assertEqual((u["frist"], u["frist_offen"], u["rest"], u["resturlaub_behalten"]), ("", 0, 47, True))
        self.assertEqual(self.stand(2027)["uebertrag"], 47)

    def test_zutun_text(self):
        e = [e for e in zutun.eintraege(self.db, date(2026, 3, 1), {}) if e["id"] == "resturlaub-frist-2025"][0]
        self.assertEqual(e["text"], "Resturlaub 2025: noch 20 Tage bis 31.03. Danach verfallen sie voraussichtlich.")
        e = [e for e in zutun.eintraege(self.db, date(2026, 4, 1), {}) if e["id"] == "resturlaub-2025"][0]
        self.assertIn("20 Tage aus 2025 verfallen voraussichtlich", e["text"])

    def test_behalten_speichern_und_sync(self):
        from routen.routen_urlaub import urlaub_speichern
        urlaub_speichern(self.db, {"jahr": 2026, "resturlaub_behalten": True})
        self.assertTrue(self.stand()["resturlaub_behalten"])
        self.assertTrue(SYNC_META.fullmatch("resturlaub_behalten_2026"))
        self.assertTrue(meta_eintrag_gueltig("resturlaub_behalten_2026", "1"))
        self.assertFalse(meta_eintrag_gueltig("resturlaub_behalten_2026", "ja"))
        with self.assertRaises(ValueError):
            sync._wert_meta("resturlaub_behalten_2026", {"v": "2"})

    def test_behalten_warmer_zwischenspeicher(self):
        """db._reste ist schon gefüllt; „behalten“ danach umschalten muss den Übertrag 2027 neu rechnen (27 → 47 → 27)."""
        from routen.routen_urlaub import urlaub_speichern
        self.assertEqual(self.stand(2027)["uebertrag"], 27)
        urlaub_speichern(self.db, {"jahr": 2026, "resturlaub_behalten": True})
        self.assertEqual(self.stand(2027)["uebertrag"], 47)
        urlaub_speichern(self.db, {"jahr": 2026, "resturlaub_behalten": False})
        self.assertEqual(self.stand(2027)["uebertrag"], 27)

    def test_behalten_nur_wahr_oder_falsch(self):
        from routen.routen_urlaub import urlaub_speichern
        for falsch in ("1", 1, None, "ja"):
            with self.subTest(wert=falsch), self.assertRaises(Fehler):
                urlaub_speichern(self.db, {"jahr": 2026, "resturlaub_behalten": falsch})
        self.assertFalse(self.stand()["resturlaub_behalten"])

    def test_startwerte_ab_nach_der_frist(self):
        """Erfassung ab 10.11.2026 mit 4 Tagen Start-Urlaub, Übertrag von Hand 10: der Start-Urlaub zählt (günstig) vor der Frist,
        also verfallen voraussichtlich 6: 30 + 10 − 4 − 6 = 30 (ohne die drei Tage im Sommer, die vor „ab“ liegen)."""
        self.db.startwerte_setzen({"ab": "2026-11-10", "ho_min": 0, "dst_min": 0, "urlaub": 4, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.db.uebertrag_setzen(2026, 10)
        with am(date(2026, 11, 23)):
            u = self.stand()
        self.assertEqual((u["frist_offen"], u["rest"]), (6, 30))

    def test_ansparen_von_hand_nicht_mehr(self):
        with self.assertRaises(zutun.AnsparFehler):
            zutun.jahreswechsel_ansparen(self.db, date(2026, 1, 20), 3)


class Demo(unittest.TestCase):
    """Dauerregel Demo: Mit Modul Urlaub zeigt die Demo einen Resturlaub aus dem Vorjahr mit Frist, ohne Modul keinen."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _stand(self, werte, heute=date(2031, 6, 18)):
        """Liefert den Urlaubsstand einer mit Demo-Tagen befüllten Datenbank nach den übergebenen Regeln."""
        from daten import demo
        konfig.aendern(werte, "rueckwirkend")
        db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))
        demo.befuellen(db, heute, 1)
        return bericht.urlaub_stand(db, heute.year)

    def test_beamte_mit_ansparen(self):
        for samen_werte in (BEAMTE, ANGESTELLT):
            u = self._stand(samen_werte)
            self.assertGreater(u["uebertrag"], 0)
            self.assertTrue(u["frist"])

    def test_ohne_urlaub_kein_uebertrag(self):
        u = self._stand({"module_aus": ["urlaub"]})
        self.assertEqual((u["uebertrag"], u["frist_offen"]), (0, 0))


class Dienstverhaeltnis(unittest.TestCase):
    """Prüfbefund 2 (23.11.2026): Das Dienstverhältnis ist eine eigene Regel „dienstverhaeltnis“, unabhängig von Kind krank (Modul und Vorgabe)."""

    def setUp(self):
        """Legt eine Datenbank mit 10 Tagen Übertrag aus 2026 an."""
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))
        self.db.uebertrag_setzen(2026, 10)

    def test_ab_werk_angestellt(self):
        self.assertEqual(konfig.STANDARD["dienstverhaeltnis"], "angestellt")
        self.assertEqual(bericht.urlaub_stand(self.db, 2026)["frist"], "2026-03-31")

    def test_beamte_mit_eigenem_kind_krank_wert(self):
        """Beamtin mit eigener Kind-krank-Zahl: Frist 30.06. (vorher galt mit „eigen“ die Angestellten-Regel)."""
        konfig.setzen({"dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "eigen", "kind_krank_max": 5})
        u = bericht.urlaub_stand(self.db, 2026)
        self.assertEqual((u["frist"], u["dienstverhaeltnis"], u["kind_krank_max"]), ("2026-06-30", "beamte_by", 5))

    def test_kind_krank_beamte_aendert_die_frist_nicht(self):
        konfig.setzen({"kind_krank_dienst": "beamte_by"})
        self.assertEqual(bericht.urlaub_stand(self.db, 2026)["frist"], "2026-03-31")

    def test_kind_krank_aus_aendert_nichts(self):
        konfig.setzen({**BEAMTE, "module_aus": ["kind_krank"]})
        self.assertEqual(bericht.urlaub_stand(self.db, 2026)["frist"], "2026-06-30")

    def test_alte_regeln_ohne_schluessel(self):
        """Gespeicherte Regeln ohne „dienstverhaeltnis“ (vor dem Prüfbefund): Beamte Bayern bei Kind krank heißt Beamte Bayern, sonst angestellt."""
        for kk, zahl, erwartet in (("beamte_by", 10, "beamte_by"), ("gesetzlich", 10, "angestellt"), ("eigen", 5, "angestellt")):
            with self.subTest(kk=kk):
                self.db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {"kind_krank_dienst": kk, "kind_krank_max": zahl}}]}))
                konfig.laden(self.db)
                self.assertEqual(konfig.fuer(date(2026, 1, 1))["dienstverhaeltnis"], erwartet)

    def test_gespeicherter_wert_gilt_vor_kind_krank(self):
        self.db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {"kind_krank_dienst": "beamte_by", "dienstverhaeltnis": "angestellt"}}]}))
        konfig.laden(self.db)
        self.assertEqual(konfig.fuer(date(2026, 1, 1))["dienstverhaeltnis"], "angestellt")

    def test_pruefen(self):
        for wert in ("tarif", "", None, 1, True, ["beamte_by"], "eigene", "Eigene Frist"):
            with self.subTest(wert=wert):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.pruefen({"dienstverhaeltnis": wert})
                self.assertEqual(konfig.pruefen({"dienstverhaeltnis": wert, "wochenstunden": 30}, gespeichert=True), {"wochenstunden": 30.0})
        self.assertEqual(konfig.pruefen({"dienstverhaeltnis": "beamte_by"}), {"dienstverhaeltnis": "beamte_by"})


EIGEN = {"dienstverhaeltnis": "eigen"}


class EigeneFrist(Grundlage):
    """Entscheidung des Entwicklers 23.11.2026: Dienstverhältnis „Eigene Frist“ für andere Beamte (Bund, andere Länder). Regeln resturlaub_frist (MM-TT im
    Folgejahr, ab Werk 03-31, nie 02-29) und resturlaub_ansparen (ab Werk nein). Verfall sicher, kein „Resturlaub behalten“, Kappung ab Werk aus.
    Daten aus Grundlage: Übertrag 2025 → 2026 = 20; Urlaub 2026 am 29.06., 30.06. und 01.07."""

    def test_namen_und_vorgaben(self):
        self.assertEqual(konfig.DIENSTVERHAELTNISSE["eigen"], "Eigene Frist")
        self.assertEqual((konfig.STANDARD["resturlaub_frist"], konfig.STANDARD["resturlaub_ansparen"], konfig.STANDARD["dienstverhaeltnis"]),
                         ("03-31", False, "angestellt"))

    def test_pruefen(self):
        for tag in ("01-01", "03-31", "06-30", "12-31", "02-28"):
            with self.subTest(tag=tag):
                self.assertEqual(konfig.pruefen({"resturlaub_frist": tag}), {"resturlaub_frist": tag})
        for falsch in ("02-29", "02-30", "13-01", "00-10", "3-31", "31.03.", "", None, 331, True, ["03-31"]):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.pruefen({"resturlaub_frist": falsch})
                self.assertEqual(konfig.pruefen({"resturlaub_frist": falsch, "wochenstunden": 30}, gespeichert=True), {"wochenstunden": 30.0})
        self.assertEqual(konfig.pruefen({"resturlaub_ansparen": True, "dienstverhaeltnis": "eigen"}), {"resturlaub_ansparen": True, "dienstverhaeltnis": "eigen"})
        for falsch in ("ja", 1, 0, None, "true"):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.pruefen({"resturlaub_ansparen": falsch})
                self.assertEqual(konfig.pruefen({"resturlaub_ansparen": falsch, "wochenstunden": 30}, gespeichert=True), {"wochenstunden": 30.0})

    def test_ab_werk_31_03_verfaellt_sicher(self):
        """Eigene Frist ohne weitere Wahl: bis 31.03., kein Urlaub davor, also verfallen alle 20 Tage sicher; kein Haken „behalten“."""
        konfig.setzen(EIGEN)
        with am(date(2026, 12, 1)):
            u = self.stand()
        self.assertEqual((u["frist"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["frist_sicher"], u["frist_ansparen"]),
                         ("2026-03-31", 20, 0, 20, True, False))
        self.assertFalse(u["behalten_moeglich"])
        self.assertEqual(u["rest"], 30 + 20 - 20 - 3)
        self.assertEqual((u["dienstverhaeltnis"], u["resturlaub_frist"], u["resturlaub_ansparen"]), ("eigen", "03-31", False))

    def test_30_06_mit_ansparen_wie_beamte_bayern(self):
        """Frist 30.06., ansparen: vor der Frist 2 Tage genommen, offen 18, angespart höchstens 15 (Hälfte von 30), 3 verfallen.
        Gleiche Zahlen wie Beamte Bayern."""
        konfig.setzen({**EIGEN, "resturlaub_frist": "06-30", "resturlaub_ansparen": True})
        with am(date(2026, 12, 1)):
            u = self.stand()
        konfig.setzen(BEAMTE)
        with am(date(2026, 12, 1)):
            b = self.stand()
        for feld in ("frist", "frist_offen", "frist_angespart", "frist_verfallen", "frist_sicher", "frist_ansparen", "rest", "konten"):
            self.assertEqual(u[feld], b[feld], feld)
        self.assertEqual((u["frist"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"]), ("2026-06-30", 18, 15, 3))

    def test_ansparen_nur_mit_modul(self):
        konfig.setzen({**EIGEN, "resturlaub_frist": "06-30", "resturlaub_ansparen": True, "module_aus": ["angespart"]})
        with am(date(2026, 12, 1)):
            u = self.stand()
        self.assertEqual((u["frist_ansparen"], u["frist_angespart"], u["frist_verfallen"], u["frist_sicher"]), (False, 0, 18, True))

    def test_ohne_ansparen_verfaellt_alles(self):
        konfig.setzen({**EIGEN, "resturlaub_frist": "06-30"})
        with am(date(2026, 12, 1)):
            u = self.stand()
        self.assertEqual((u["frist_offen"], u["frist_angespart"], u["frist_verfallen"]), (18, 0, 18))
        self.assertEqual(bericht.konten(self.db, 2027), [])

    def test_behalten_gilt_nicht(self):
        """Ein Haken „Resturlaub behalten“ aus der Zeit als Angestellte hebt die eigene Frist nicht auf."""
        self.db.meta_setzen("resturlaub_behalten_2026", "1")
        konfig.setzen({**EIGEN, "resturlaub_frist": "06-30"})
        with am(date(2026, 12, 1)):
            u = self.stand()
        self.assertEqual((u["frist"], u["frist_verfallen"], u["behalten_moeglich"]), ("2026-06-30", 18, False))

    def test_regeln_wirken_nur_bei_eigener_frist(self):
        for dienst, frist, sicher in (("angestellt", "2026-03-31", False), ("beamte_by", "2026-06-30", True)):
            with self.subTest(dienst=dienst):
                konfig.setzen({"dienstverhaeltnis": dienst, "resturlaub_frist": "10-15", "resturlaub_ansparen": dienst == "angestellt"})
                with am(date(2026, 12, 1)):
                    u = self.stand()
                self.assertEqual((u["frist"], u["frist_sicher"], u["frist_ansparen"]), (frist, sicher, dienst == "beamte_by"))

    def test_frist_31_12(self):
        """Frist am Jahresende: bis 31.12. 3 Tage genommen, offen 17, angespart 15, 2 verfallen; das Konto 2025 ist ab 01.01.2027 buchbar
        (bis Ende 2028); der Übertrag 2026 → 2027 ist 30 + 20 − 17 − 3 = 30."""
        konfig.setzen({**EIGEN, "resturlaub_frist": "12-31", "resturlaub_ansparen": True})
        with am(date(2026, 12, 31)):
            u = self.stand()
        self.assertEqual((u["frist"], u["frist_vorbei"], u["rest"]), ("2026-12-31", False, 30 + 20 - 3))
        with am(date(2027, 1, 2)):
            u = self.stand()
            n = self.stand(2027)
        self.assertEqual((u["frist_vorbei"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["rest"]), (True, 17, 15, 2, 30))
        self.assertEqual(n["uebertrag"], 30)
        k = [k for k in bericht.konten(self.db, 2027) if k.herkunft == 2025]
        self.assertEqual([(k.tage, k.zuschlag_ab) for k in k], [(15, date(2027, 1, 1))])
        self.assertEqual(ur.verfaellt_am(2025), date(2028, 12, 31))

    def test_frist_01_01(self):
        """Frist am 01.01. (Neujahr, kein Urlaubstag möglich): der ganze Übertrag verfällt ab 02.01."""
        konfig.setzen({**EIGEN, "resturlaub_frist": "01-01"})
        with am(date(2026, 1, 2)):
            u = self.stand()
        self.assertEqual((u["frist"], u["frist_vorbei"], u["frist_offen"], u["frist_verfallen"]), ("2026-01-01", True, 20, 20))

    def test_regelwechsel_im_jahr_gilt_der_wert_am_01_01(self):
        """Ändert die Person die Frist im Jahr, gilt für dieses Urlaubsjahr weiter der Wert vom 01.01.; ab dem nächsten Jahr der neue."""
        konfig.setzen({**EIGEN, "resturlaub_frist": "06-30"})
        konfig.aendern({"resturlaub_frist": "04-15", "resturlaub_ansparen": True}, "ab_datum", "2026-03-01")
        with am(date(2026, 12, 1)):
            self.assertEqual((self.stand()["frist"], self.stand()["frist_ansparen"]), ("2026-06-30", False))
            self.assertEqual((self.stand(2027)["frist"], self.stand(2027)["frist_ansparen"]), ("2027-04-15", True))

    def test_jahreswechsel_ab_folgejahr(self):
        """Eigene Frist erst ab 2027 (wie die Seite speichert: ab 1.1. des Jahres): 2026 bleibt Angestellte (31.03., voraussichtlich)."""
        konfig.aendern({**EIGEN, "resturlaub_frist": "09-30"}, "ab_datum_folgend", "2027-01-01")
        with am(date(2026, 12, 1)):
            self.assertEqual((self.stand()["frist"], self.stand()["frist_sicher"]), ("2026-03-31", False))
            self.assertEqual((self.stand(2027)["frist"], self.stand(2027)["frist_sicher"]), ("2027-09-30", True))

    def test_teilzeit_grenze_haelfte_des_vorjahres(self):
        """Teilzeit 2025: Anspruch 18, Rest 8; Frist 30.06., ansparen: offen 8 − 2 = 6, Grenze 9, also alles angespart."""
        self.db.jahr_setzen(2025, 18, [])
        konfig.setzen({**EIGEN, "resturlaub_frist": "06-30", "resturlaub_ansparen": True})
        with am(date(2026, 12, 1)):
            u = self.stand()
        self.assertEqual((u["uebertrag"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"]), (8, 6, 6, 0))

    def test_zusatzurlaub_im_rest_verfaellt_an_der_frist(self):
        """Schwerbehinderung (30 + 5), 2025 nur 3 Tage genommen (Grundlage: 10, hier eigene Datenbank): Rest 32 = Zusatz 2 + Erholung 30.
        Frist 30.06., ansparen: angespart nur aus Erholung, höchstens 15; 2026 vor der Frist 2 Tage → offen 30, angespart 15, verfallen 15
        (davon 2 Zusatz). Gleiche Zahlen wie Beamte Bayern."""
        db = Db(os.path.join(tempfile.mkdtemp(), "z.db"))
        for d in _werktage(date(2025, 7, 1), 3):
            db.tag_setzen(d, 0, 0, "urlaub", "")
        for d in (date(2026, 6, 29), date(2026, 6, 30)):
            db.tag_setzen(d, 0, 0, "urlaub", "")
        werte = {}
        for dienst in ({**EIGEN, "resturlaub_frist": "06-30", "resturlaub_ansparen": True}, BEAMTE):
            konfig.setzen({**dienst, "zusatzurlaub_art": "schwerbehinderung"})
            with am(date(2026, 12, 1)):
                u = bericht.urlaub_stand(db, 2026)
            werte[dienst["dienstverhaeltnis"]] = (u["uebertrag"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["rest"])
        self.assertEqual(werte["eigen"], (32, 30, 15, 15, 35 + 32 - 2 - 30))
        self.assertEqual(werte["eigen"], werte["beamte_by"])

    def test_kappung_ab_werk_aus(self):
        self.assertFalse(konfig.kappung_an({**konfig.STANDARD, **EIGEN}))
        self.assertTrue(konfig.kappung_an({**konfig.STANDARD, **EIGEN, "gleitzeit_kappung": "an"}))

    def test_zu_tun_meldet_die_frist(self):
        """42 Tage vor der eigenen Frist (30.06.) gelb, Verfall sicher (kein „voraussichtlich“)."""
        konfig.setzen({**EIGEN, "resturlaub_frist": "06-30"})
        e = [e for e in zutun.eintraege(self.db, date(2026, 5, 19), {}) if e["id"] == "resturlaub-frist-2025"]
        self.assertEqual([e["stufe"] for e in e], ["gelb"])
        self.assertIn("30.06.", e[0]["text"])
        self.assertNotIn("voraussichtlich", e[0]["text"])

    def test_alte_daten_unveraendert(self):
        """Regeln ohne die neuen Schlüssel (älteres Gerät, alte Sicherung): Vorgabe, die Frist der anderen Dienstverhältnisse bleibt."""
        self.db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {"dienstverhaeltnis": "beamte_by"}}]}))
        konfig.laden(self.db)
        w = konfig.fuer(date(2026, 1, 1))
        self.assertEqual((w["resturlaub_frist"], w["resturlaub_ansparen"]), ("03-31", False))
        with am(date(2026, 12, 1)):
            self.assertEqual(self.stand()["frist"], "2026-06-30")


class EigeneFristZuTunUeberJahreswechsel(EigenBasis):
    """„Zu tun“ bei eigener Frist nahe am Jahreswechsel (Befunde der Prüfung 23.11.2026): Die Warnung 42/14 Tage vorher beginnt bei einer
    Frist im Januar schon im Dezember; der Hinweis nach der Frist erscheint auch bei Frist 31.12. (mindestens 42 Tage lang)."""

    def kennungen(self, frist: str, heute: date) -> dict:
        """Einträge resturlaub-* der Karte „Zu tun“ am Tag heute bei eigener Frist frist (MM-TT, Ansparen ab Werk nein), Rest 2025 = 10,
        4 Tage Urlaub im März 2026: {Kennung: Stufe}."""
        self.eigen(frist)
        db = self.db()
        with heute_ist(heute) as h:
            return {e["id"]: e["stufe"] for e in zutun.eintraege(db, h, {}) if e["id"].startswith("resturlaub")}

    def test_frist_15_01_warnt_ab_dezember(self):
        """Frist 15.01.2027 für den Rest 2026 (26 Tage offen): 03.12.2026 43 Tage → nichts, 04.12. 42 → gelb, 01.01.2027 14 → rot."""
        for heute, erwartet in ((date(2026, 12, 3), None), (date(2026, 12, 4), "gelb"), (date(2026, 12, 31), "gelb"),
                                (date(2027, 1, 1), "rot"), (date(2027, 1, 15), "rot")):
            with self.subTest(heute=heute):
                self.assertEqual(self.kennungen("01-15", heute).get("resturlaub-frist-2026"), erwartet)

    def test_frist_15_01_text_im_dezember(self):
        """04.12.2026: offen ist der Rest 2026 = 30 − 4 = 26 (die 10 aus 2025 sind am 15.01.2026 verfallen), Frist 15.01., sicher verfallen."""
        self.eigen("01-15")
        (stufe, text), = hinweise(self.db(), date(2026, 12, 4), "15.01.")
        self.assertEqual(stufe, "gelb")
        self.assertIn("Resturlaub 2026: noch 26 Tage bis 15.01.", text)
        self.assertNotIn("voraussichtlich", text)

    def test_frist_31_12_hinweis_danach(self):
        """Frist 31.12.2026 (6 Tage aus 2025 verfallen): Hinweis resturlaub-2025 vom 01.01.2027 bis 11.02.2027 (42 Tage), am 12.02. nicht mehr."""
        for heute, erwartet in ((date(2026, 12, 31), None), (date(2027, 1, 1), "info"), (date(2027, 2, 11), "info"),
                                (date(2027, 2, 12), None)):
            with self.subTest(heute=heute):
                self.assertEqual(self.kennungen("12-31", heute).get("resturlaub-2025"), erwartet)

    def test_frist_31_03_hinweis_bleibt_im_jahr(self):
        """Frist 31.03. (früh im Jahr): Hinweis nach der Frist wie bisher bis 31.12.2026, im neuen Jahr nicht mehr."""
        self.assertEqual(self.kennungen("03-31", date(2026, 12, 31)).get("resturlaub-2025"), "info")
        self.assertIsNone(self.kennungen("03-31", date(2027, 1, 1)).get("resturlaub-2025"))


if __name__ == "__main__":
    unittest.main()
