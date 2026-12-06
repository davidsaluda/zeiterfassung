# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zu „Resturlaub und Ansparen“ (Entscheidungen des Entwicklers vom 23.11.2026), nur aus der Spezifikation geschrieben,
ohne den Code des bauenden Zweigs. Geprüft wird über Schnittstellen, die es auf main schon gibt:
bericht.urlaub_stand (= GET /api/urlaub/<J>: Felder rest, uebertrag, konten), routen_zeiten.tag_speichern (= PUT /api/tag, Art „angespart“)
und zutun.eintraege (= Karte „Zu tun“). Auf main dürfen diese Tests rot sein, solange die Funktion fehlt.

Spezifikation kurz: Resturlaub des Vorjahres hat je Dienstverhältnis eine Frist. Angestellte 31.03. des Folgejahres (danach „verfällt
voraussichtlich“, je Jahr „Resturlaub behalten“), Beamte Bayern 30.06.; mit Modul „angesparter Urlaub“ wird am 30.06. der Rest als Konto
(Herkunft = Vorjahr) angespart, höchstens die Hälfte des Vorjahres-Anspruchs (absolut 15), der Rest darüber verfällt; das Konto ist erst
ab 01.07. buchbar. Bis zur Frist wird der Vorjahresrest zuerst verbraucht. Erst ab Urlaubsjahr 2025 (erste Frist 2026).
„Zu tun“ warnt ab 6 Wochen (42 Tage, gelb) und ab 14 Tagen (rot) vor der Frist; „ab“ gelesen als „höchstens so viele Tage“ (wie _verfall).

Alle Erwartungswerte sind von Hand gerechnet; Anspruch ab Werk 30 Tage, Bundesland Bayern, Mo–Fr. Die Urlaubstage liegen in Wochen ohne
Feiertag (Juli 2024/2025/2027, März und Mai 2026). Rest eines Jahres = Anspruch + Übertrag − genommen (heute bericht._uebertrag).

Annahmen über Namen, die die Spezifikation nicht festlegt, stehen gesammelt im Block ANNAHMEN unten."""
import contextlib
import sys
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig
from kern import bericht
from kern import zutun
from routen import routen_urlaub
from routen import routen_zeiten
from routen.eingabe import Fehler
from tests.vorlage import frisch

# ---------------------------------------------------------------- ANNAHMEN (unklare Stellen der Spezifikation)
# 1. „Auswahl wie Kind krank“: seit dem Prüfbefund 23.11.2026 eine eigene Regel dienstverhaeltnis ("angestellt" = alle anderen, "beamte_by").
#    Erwartete Stelle: daten/konfig.py (STANDARD, KIND_KRANK_DIENSTE). Baut der Zweig eine eigene Regel, nur DIENST_SCHLUESSEL ändern.
DIENST_SCHLUESSEL = "dienstverhaeltnis"                # Prüfbefund 2: eigene Regel, nicht mehr kind_krank_dienst
BEAMTE_BY = "beamte_by"
# 2. „Resturlaub behalten“ je Jahr: Schalter im Urlaubsjahr, das den Rest bekommt (Folgejahr), über PUT /api/urlaub.
#    Erwartete Stelle: routen/routen_urlaub.urlaub_speichern. Name geraten; bei anderem Namen nur BEHALTEN_SCHLUESSEL ändern.
BEHALTEN_SCHLUESSEL = "resturlaub_behalten"
# 3. Der Hinweis in „Zu tun“ nennt das Fristdatum (TT.MM.) im Text; seine Kennung ist neu (keine der vorhandenen unten).
ANDERE_KENNUNGEN = {"sicherung-nie", "sicherung-alt", "tage-fehlen", "stempel-offen", "stempel-vergessen", "attest-fehlt", "quote-grenze",
                    "quote-monat", "saldo-grenze", "admin-passwort-offen", "admin-papierkorb", "update-da",
                    "update-anderes-geraet", "abgleich-passwort", "abgleich-anmeldung", "abgleich-fehler", "abgleich-konflikte", "abgleich-alt"}
# --------------------------------------------------------------------------------------------------------------------

EIGENE_PAKETE = ("kern", "daten", "routen", "ausgabe", "server", "urheber", "pruefdaten")


@contextlib.contextmanager
def heute_ist(tag: date):
    """Friert „heute“ in allen App-Modulen ein (date.today, datetime.now/today), damit die Frist nicht vom echten Datum abhängt.
    Gibt den Tag als Objekt der eingefrorenen Klasse zurück (für zutun.eintraege)."""
    class FesterTag(date):
        """date mit festem today()."""
        @classmethod
        def today(cls):
            """Der eingefrorene Tag."""
            return cls(tag.year, tag.month, tag.day)

    class FesteZeit(datetime):
        """datetime mit festem now()/today() (12:00 Uhr am eingefrorenen Tag)."""
        @classmethod
        def now(cls, tz=None):
            """Der eingefrorene Tag um 12 Uhr."""
            return cls(tag.year, tag.month, tag.day, 12, 0, tzinfo=tz)

        @classmethod
        def today(cls):
            """Wie now() ohne Zeitzone."""
            return cls.now()

    with contextlib.ExitStack() as st:
        for name, mod in list(sys.modules.items()):
            if mod is None or name.split(".")[0] not in EIGENE_PAKETE:
                continue
            if getattr(mod, "date", None) is date:
                st.enter_context(mock.patch.object(mod, "date", FesterTag))
            if getattr(mod, "datetime", None) is datetime:
                st.enter_context(mock.patch.object(mod, "datetime", FesteZeit))
        yield FesterTag.today()


def werktage(start: date, n: int) -> list:
    """Die ersten n Tage Mo–Fr ab start (die Tests wählen Zeiträume ohne Feiertag in Bayern)."""
    r, d = [], start
    while len(r) < n:
        if d.weekday() < 5:
            r.append(d)
        d += timedelta(days=1)
    return r


def urlaub(db, tage) -> None:
    """Trägt an jedem Tag einen ganzen Tag Erholungsurlaub ein."""
    for d in tage:
        db.tag_setzen(d, 0, 0, "urlaub", "")


def rest_2025(db, rest: int) -> None:
    """Urlaubsjahr 2025 mit Anspruch 30 so füllen, dass rest Tage übrig bleiben: 30 − rest Urlaubstage ab Di 01.07.2025."""
    urlaub(db, werktage(date(2025, 7, 1), 30 - rest))


MAERZ_2026_4 = werktage(date(2026, 3, 2), 4)        # Mo 02.03. bis Do 05.03.2026, vor beiden Fristen
MAERZ_2026_12 = werktage(date(2026, 3, 2), 12)      # 02.03. bis Di 17.03.2026
MAI_2026_3 = werktage(date(2026, 5, 4), 3)          # Mo 04.05. bis Mi 06.05.2026, nach dem 31.03., vor dem 30.06.
JULI_2026_3 = werktage(date(2026, 7, 6), 3)         # Mo 06.07. bis Mi 08.07.2026, nach dem 30.06.


def stand(db, jahr: int, heute: date) -> dict:
    """bericht.urlaub_stand am Tag „heute“ (Antwort von GET /api/urlaub/<jahr>)."""
    with heute_ist(heute):
        return bericht.urlaub_stand(db, jahr)


def konto(st: dict, herkunft: int):
    """Tage des Kontos mit dieser Herkunft im Stand, None ohne Konto (oder Konto mit 0 Tagen)."""
    k = next((k for k in st["konten"] if k["herkunft"] == herkunft), None)
    return k["tage"] if k and k["tage"] else None


def frist_hinweise(db, heute: date, frist_text: str) -> list:
    """Einträge der Karte „Zu tun“ am Tag heute, die die Frist (TT.MM.) nennen und keine der vorhandenen Kennungen tragen; [(Stufe)]."""
    with heute_ist(heute) as h:
        r = zutun.eintraege(db, h, {})
    return [e["stufe"] for e in r if e["id"] not in ANDERE_KENNUNGEN and frist_text in e["text"]]


class Basis(unittest.TestCase):
    """Regeln ab Werk vor und nach jedem Test."""

    def setUp(self):
        """Regeln zurücksetzen (auch nach dem Test)."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def beamte(self, modul_angespart: bool = True) -> None:
        """Dienstverhältnis Beamte Bayern, wahlweise mit abgeschaltetem Modul „angesparter Urlaub“."""
        konfig.aendern({DIENST_SCHLUESSEL: BEAMTE_BY}, "rueckwirkend")
        if not modul_angespart:
            konfig.aendern({"module_aus": ["angespart"]}, "rueckwirkend")


class Angestellte(Basis):
    """Ab Werk „angestellt“: Frist 31.03. des Folgejahres, kein automatisches Konto."""

    def db_rest10_maerz4(self):
        """Rest 2025 = 30 − 20 = 10; 2026 vier Tage Urlaub im März (vor der Frist, aus dem Vorjahresrest)."""
        db = frisch()
        rest_2025(db, 10)
        urlaub(db, MAERZ_2026_4)
        return db

    def test_am_31_03_ist_der_rest_noch_da(self):
        """Fristtag zählt noch: 30 + 10 − 4 = 36."""
        self.assertEqual(stand(self.db_rest10_maerz4(), 2026, date(2026, 3, 31))["rest"], 36)

    def test_am_01_04_verfaellt_der_rest_voraussichtlich(self):
        """Ab 01.04.: vom Vorjahresrest 10 sind 4 verbraucht, 6 verfallen voraussichtlich: 30 + 10 − 4 − 6 = 30. Kein Konto 2025."""
        st = stand(self.db_rest10_maerz4(), 2026, date(2026, 4, 1))
        self.assertEqual(st["rest"], 30)
        self.assertIsNone(konto(st, 2025))

    def test_resturlaub_behalten(self):
        """Mit „Resturlaub behalten“ für 2026 verfällt nichts: am 01.04. weiter 30 + 10 − 4 = 36. Erwartete Stelle: PUT /api/urlaub (Annahme 2)."""
        db = self.db_rest10_maerz4()
        routen_urlaub.urlaub_speichern(db, {"jahr": 2026, BEHALTEN_SCHLUESSEL: True})
        self.assertEqual(stand(db, 2026, date(2026, 4, 1))["rest"], 36)

    def test_vorjahresrest_wird_zuerst_verbraucht(self):
        """4 Tage im März zählen auf den Vorjahresrest (10 → 6 verfallen), 3 Tage im Mai auf 2026: 30 + 10 − 7 − 6 = 27.
        Zöge der März vom Jahr 2026 ab, verfielen 10 und es blieben 23."""
        db = self.db_rest10_maerz4()
        urlaub(db, MAI_2026_3)
        self.assertEqual(stand(db, 2026, date(2026, 12, 1))["rest"], 27)

    def test_uebertrag_ins_folgejahr_nach_verfall(self):
        """Übertrag 2027 = Rest 2026 = 27 (Fall davor); der verfallene Rest wandert nicht mit."""
        db = self.db_rest10_maerz4()
        urlaub(db, MAI_2026_3)
        self.assertEqual(stand(db, 2027, date(2027, 1, 15))["uebertrag"], 27)

    def test_uebertrag_von_hand_bleibt_massgeblich(self):
        """Übertrag 2026 von Hand 5 (statt automatisch 10): vor der Frist 30 + 5 − 4 = 31, danach 5 − 4 = 1 verfällt: 30."""
        db = self.db_rest10_maerz4()
        db.uebertrag_setzen(2026, 5)
        self.assertEqual(stand(db, 2026, date(2026, 3, 31))["rest"], 31)
        self.assertEqual(stand(db, 2026, date(2026, 4, 1))["rest"], 30)

    def test_rest_null(self):
        """Rest 2025 = 0: vor und nach der Frist 30, kein Hinweis in „Zu tun“."""
        db = frisch()
        rest_2025(db, 0)
        self.assertEqual(stand(db, 2026, date(2026, 3, 31))["rest"], 30)
        self.assertEqual(stand(db, 2026, date(2026, 4, 1))["rest"], 30)
        self.assertEqual(frist_hinweise(db, date(2026, 3, 17), "31.03."), [])

    def test_zu_tun_grenzen_2026(self):
        """Frist 31.03.2026 (6 Tage Rest offen): 16.02. 43 Tage → nichts, 17.02. 42 → gelb, 16.03. 15 → gelb, 17.03. 14 → rot, 31.03. 0 → rot."""
        db = self.db_rest10_maerz4()
        for heute, erwartet in ((date(2026, 2, 16), []), (date(2026, 2, 17), ["gelb"]), (date(2026, 3, 16), ["gelb"]),
                                (date(2026, 3, 17), ["rot"]), (date(2026, 3, 31), ["rot"])):
            with self.subTest(heute=heute):
                self.assertEqual(frist_hinweise(db, heute, "31.03."), erwartet)


class Schaltjahr2028(Basis):
    """Angestellte, Urlaubsjahr 2027 mit Rest 10 (20 Tage ab Do 01.07.2027 bis Mi 28.07.2027), Frist 31.03.2028; Februar hat 29 Tage."""

    def db(self):
        """Rest 2027 = 30 − 20 = 10, 2028 noch nichts genommen."""
        db = frisch()
        urlaub(db, werktage(date(2027, 7, 1), 20))
        return db

    def test_rest_am_29_02_und_um_die_frist(self):
        """29.02.2028 und 31.03.2028: 30 + 10 = 40; 01.04.2028: 10 verfallen voraussichtlich → 30."""
        db = self.db()
        self.assertEqual(stand(db, 2028, date(2028, 2, 29))["rest"], 40)
        self.assertEqual(stand(db, 2028, date(2028, 3, 31))["rest"], 40)
        self.assertEqual(stand(db, 2028, date(2028, 4, 1))["rest"], 30)

    def test_zu_tun_grenzen_mit_29_februar(self):
        """31.03.2028 − 42 Tage = 18.02.2028 (2026 war es der 17.02.): 17.02. 43 → nichts, 18.02. 42 → gelb, 29.02. 31 → gelb,
        16.03. 15 → gelb, 17.03. 14 → rot."""
        db = self.db()
        for heute, erwartet in ((date(2028, 2, 17), []), (date(2028, 2, 18), ["gelb"]), (date(2028, 2, 29), ["gelb"]),
                                (date(2028, 3, 16), ["gelb"]), (date(2028, 3, 17), ["rot"])):
            with self.subTest(heute=heute):
                self.assertEqual(frist_hinweise(db, heute, "31.03."), erwartet)


class BeamteMitModul(Basis):
    """Beamte Bayern mit Modul „angesparter Urlaub“: Frist 30.06., Rest wird als Konto 2025 angespart (höchstens Anspruch 2025 / 2, absolut 15)."""

    def db(self, rest: int, tage_2026=()):
        """Beamte, Rest 2025 = rest, dazu Urlaub 2026 an den Tagen tage_2026."""
        self.beamte()
        db = frisch()
        rest_2025(db, rest)
        urlaub(db, tage_2026)
        return db

    def test_29_06_und_30_06_noch_kein_konto(self):
        """Rest 10, 4 Tage im März: am 29.06. und am Fristtag 30.06. Rest 30 + 10 − 4 = 36, noch kein Konto 2025."""
        db = self.db(10, MAERZ_2026_4)
        for heute in (date(2026, 6, 29), date(2026, 6, 30)):
            with self.subTest(heute=heute):
                st = stand(db, 2026, heute)
                self.assertEqual(st["rest"], 36)
                self.assertIsNone(konto(st, 2025))

    def test_01_07_rest_wird_konto(self):
        """Ab 01.07.: 10 − 4 = 6 Tage ≤ 15 → Konto 2025 mit 6 Tagen; Rest 2026 = 30 + 10 − 4 − 6 = 30."""
        st = stand(self.db(10, MAERZ_2026_4), 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 6)
        self.assertEqual(st["rest"], 30)

    def test_rest_gleich_max(self):
        """Rest 15 = Max (30 / 2): Konto 2025 = 15, nichts verfällt; Rest 2026 = 30."""
        st = stand(self.db(15), 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 15)
        self.assertEqual(st["rest"], 30)

    def test_rest_ueber_max(self):
        """Rest 20 > Max 15: Konto 2025 = 15, 5 verfallen; Rest 2026 = 30 + 20 − 15 − 5 = 30."""
        st = stand(self.db(20), 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 15)
        self.assertEqual(st["rest"], 30)

    def test_rest_null(self):
        """Rest 0: kein Konto 2025, Rest 2026 = 30, kein Hinweis in „Zu tun“ am 16.06."""
        db = self.db(0)
        st = stand(db, 2026, date(2026, 7, 1))
        self.assertIsNone(konto(st, 2025))
        self.assertEqual(st["rest"], 30)
        self.assertEqual(frist_hinweise(db, date(2026, 6, 16), "30.06."), [])

    def test_vorjahresrest_zuerst_verbraucht(self):
        """12 Tage vor der Frist bei Rest 10: der Vorjahresrest ist ganz verbraucht (2 Tage aus 2026) → kein Konto; Rest 30 + 10 − 12 = 28.
        Zöge der Urlaub zuerst vom Jahr 2026 ab, entstünde ein Konto mit 10 und Rest 18."""
        st = stand(self.db(10, MAERZ_2026_12), 2026, date(2026, 7, 1))
        self.assertIsNone(konto(st, 2025))
        self.assertEqual(st["rest"], 28)

    def test_urlaub_nach_der_frist_mindert_das_konto_nicht(self):
        """Rest 10, 4 Tage im März, 3 Tage im Juli: Konto 2025 bleibt 6; Rest 2026 = 30 − 3 = 27 (Stand 15.07.)."""
        st = stand(self.db(10, MAERZ_2026_4 + JULI_2026_3), 2026, date(2026, 7, 15))
        self.assertEqual(konto(st, 2025), 6)
        self.assertEqual(st["rest"], 27)

    def test_uebertrag_2027(self):
        """Übertrag 2027 = Rest 2026 = 30 (Rest 10, 4 im März, 6 angespart); das Konto zählt nicht noch einmal mit."""
        self.assertEqual(stand(self.db(10, MAERZ_2026_4), 2027, date(2027, 1, 15))["uebertrag"], 30)

    def test_drei_tage_woche_anspruch_18_max_9(self):
        """Teilzeit Mo–Mi, Anspruch 18: Max = 18 / 2 = 9. 2025 vier Tage genommen (Di 01.07., Mi 02.07., Mo 07.07., Di 08.07.) → Rest 14.
        30.06.2026: 18 + 14 = 32; 01.07.2026: Konto 2025 = 9, 5 verfallen, Rest 18."""
        self.beamte()
        konfig.aendern({"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24, "urlaub_tage": 18}, "rueckwirkend")
        db = frisch()
        urlaub(db, [date(2025, 7, 1), date(2025, 7, 2), date(2025, 7, 7), date(2025, 7, 8)])
        self.assertEqual(stand(db, 2026, date(2026, 6, 30))["rest"], 32)
        st = stand(db, 2026, date(2026, 7, 1))
        self.assertEqual(konto(st, 2025), 9)
        self.assertEqual(st["rest"], 18)

    def test_handkonto_2025_zaehlt_auf_das_maximum(self):
        """Rest 2025 automatisch 20; im Januar von Hand 10 angespart (Konto 2025 = 10, Übertrag 2026 von Hand 10).
        30.06.: Rest 30 + 10 = 40 (Übertrag von Hand gilt, nicht 20). 01.07.: höchstens 15 − 10 = 5 kommen dazu, kein Doppel-Ansparen:
        Konto 2025 zwischen 10 und 15 (aufstocken oder nicht ist offen), Rest 2026 = 30."""
        db = self.db(20)
        db.konto_setzen(2025, 10)
        db.uebertrag_setzen(2026, 10)
        self.assertEqual(stand(db, 2026, date(2026, 6, 30))["rest"], 40)
        st = stand(db, 2026, date(2026, 7, 1))
        self.assertTrue(10 <= konto(st, 2025) <= 15, konto(st, 2025))
        self.assertEqual(st["rest"], 30)

    def test_buchen_erst_ab_01_07(self):
        """Konto 2025 entsteht am 30.06. und ist erst ab 01.07. buchbar; ein älteres Konto (2024, 3 Tage von Hand) geht vorher.
        Stand 15.07.2026, Rest 10 → Konto 2025 = 10. 30.06. mit Konto 2025 → Fehler; 30.06. ohne Wahl → Konto 2024; 01.07. mit 2025 → gebucht."""
        db = self.db(10)
        db.konto_setzen(2024, 3)
        with heute_ist(date(2026, 7, 15)):
            with self.assertRaises(Fehler):
                routen_zeiten.tag_speichern(db, {"datum": "2026-06-30", "art": "angespart", "konto": 2025})
            routen_zeiten.tag_speichern(db, {"datum": "2026-06-30", "art": "angespart"})
            routen_zeiten.tag_speichern(db, {"datum": "2026-07-01", "art": "angespart", "konto": 2025})
        konten = {t.datum: t.konto for t in db.tage(2026) if t.art == "angespart"}
        self.assertEqual(konten, {date(2026, 6, 30): 2024, date(2026, 7, 1): 2025})

    def test_zu_tun_grenzen(self):
        """Frist 30.06.2026 (6 Tage offen): 18.05. 43 → nichts, 19.05. 42 → gelb, 15.06. 15 → gelb, 16.06. 14 → rot, 30.06. 0 → rot."""
        db = self.db(10, MAERZ_2026_4)
        for heute, erwartet in ((date(2026, 5, 18), []), (date(2026, 5, 19), ["gelb"]), (date(2026, 6, 15), ["gelb"]),
                                (date(2026, 6, 16), ["rot"]), (date(2026, 6, 30), ["rot"])):
            with self.subTest(heute=heute):
                self.assertEqual(frist_hinweise(db, heute, "30.06."), erwartet)

    def test_beamte_frist_nicht_31_03(self):
        """Beamte: am 01.04. gilt der Rest noch (30 + 10 − 4 = 36), kein Hinweis mit 31.03."""
        db = self.db(10, MAERZ_2026_4)
        self.assertEqual(stand(db, 2026, date(2026, 4, 1))["rest"], 36)
        self.assertEqual(frist_hinweise(db, date(2026, 3, 17), "31.03."), [])


class BeamteOhneModul(Basis):
    """Beamte Bayern, Modul „angesparter Urlaub“ aus: Frist 30.06., der Rest verfällt ganz, kein Konto."""

    def test_rest_verfaellt(self):
        """Rest 10, 4 Tage im März: 30.06. 36; 01.07. 6 verfallen → 30, kein Konto 2025."""
        self.beamte(modul_angespart=False)
        db = frisch()
        rest_2025(db, 10)
        urlaub(db, MAERZ_2026_4)
        self.assertEqual(stand(db, 2026, date(2026, 6, 30))["rest"], 36)
        st = stand(db, 2026, date(2026, 7, 1))
        self.assertEqual(st["rest"], 30)
        self.assertIsNone(konto(st, 2025))


class NichtsRueckwirkend(Basis):
    """Frist-Regel erst ab Urlaubsjahr 2025: der Rest aus 2024 bleibt 2025 ganz (keine Frist 31.03./30.06.2025)."""

    def db(self):
        """Rest 2024 = 30 − 20 = 10 (20 Tage ab Mo 01.07.2024), 2025 nichts genommen."""
        db = frisch()
        urlaub(db, werktage(date(2024, 7, 1), 20))
        return db

    def test_angestellte_2025(self):
        """01.04.2025: 30 + 10 = 40, nichts verfällt."""
        self.assertEqual(stand(self.db(), 2025, date(2025, 4, 1))["rest"], 40)

    def test_beamte_2025_ohne_konto_2024(self):
        """Beamte mit Modul, 01.07.2025: 40, kein Konto 2024 angespart."""
        self.beamte()
        st = stand(self.db(), 2025, date(2025, 7, 1))
        self.assertEqual(st["rest"], 40)
        self.assertIsNone(konto(st, 2024))


if __name__ == "__main__":
    unittest.main()
