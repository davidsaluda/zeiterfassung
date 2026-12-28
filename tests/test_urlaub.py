# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import unittest
from datetime import date, timedelta

from kern import bericht
from daten import konfig
from kern import planung
from kern import urlaub as ur
from routen import routen_urlaub, routen_zeiten
from routen.eingabe import Fehler
from kern.regeln import Abschnitt
from kern.urlaub import ERHOLUNG_VORGABE, Konto, erholung_rest, angespart_verfuegbar, buchbar, naechstes_konto, pruefe_konto
from kern.zeit import fmt_zahl
from tests import vorlage  # noqa: E402


class T(unittest.TestCase):
    """Prüft Resturlaub, Urlaubskonten, buchbare ganze Tage und die Obergrenze."""
    def test_rest(self):
        self.assertEqual(erholung_rest(30, 12), 18)

    def test_konten(self):
        k = [Konto(2025, 10), Konto(2026, 5), Konto(2023, 4)]
        v = angespart_verfuegbar(k, 2027, {})
        self.assertEqual(v, {2025: 10, 2026: 5})          # 2023 ist nach 4 Jahren weg
        self.assertEqual(naechstes_konto(v), 2025)
        v = angespart_verfuegbar(k, 2027, {2025: 10})
        self.assertEqual(naechstes_konto(v), 2026)
        self.assertIsNone(naechstes_konto({}))

    def test_buchbar_nur_mit_ganzem_tag(self):
        """Buchen lässt sich nur von einem nutzbaren Konto mit mindestens einem ganzen Tag Rest; das älteste davon ist als Nächstes dran."""
        k = [Konto(2023, 4), Konto(2025, 2.5), Konto(2026, 1), Konto(2027, 0)]
        self.assertEqual(buchbar(k, date(2027, 6, 1), {}), {2025: 2.5, 2026: 1})              # 2023 verfallen, 2027 leer
        self.assertEqual(buchbar(k, date(2027, 6, 1), {2025: 2}), {2026: 1})                 # ein halber Tag Rest reicht nicht
        self.assertEqual(buchbar(k, date(2026, 6, 1), {2025: 2, 2026: 1}), {2023: 4})        # 2026 gilt das Konto 2023 noch
        self.assertEqual(buchbar(k, date(2031, 6, 1), {}), {})                               # Jahreswechsel: alle Konten verfallen
        self.assertEqual(buchbar([], date(2028, 6, 1), {}), {})

    def test_max(self):
        pruefe_konto(2025, 15)
        for bad in (16, -1, float("nan")):
            with self.assertRaises(ValueError):
                pruefe_konto(2025, bad)


class UrlaubstageAusDerRegel(unittest.TestCase):
    """Entscheidung vom 19.11.2026: Ein Jahr ohne eigenen Anspruch nimmt die Regel „Urlaubstage pro Jahr“;
    fehlt auch die, gilt ERHOLUNG_VORGABE (30). Ein eigener Wert im Jahr hat Vorrang."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def regel(self, tage, modus="rueckwirkend", ab=None):
        """Setzt die Regel „Urlaubstage pro Jahr“."""
        konfig.aendern({"urlaub_tage": tage}, modus, ab)

    def anspruch(self, jahr):
        """Geltender Jahresanspruch laut Datenbank."""
        return self.db.jahr_einstellung(jahr)["anspruch"]

    def test_vorgabe_ab_werk_ist_30(self):
        self.assertEqual(ERHOLUNG_VORGABE, 30)
        self.assertEqual(konfig.STANDARD["urlaub_tage"], ERHOLUNG_VORGABE)
        self.assertEqual(self.anspruch(2038), 30.0)

    def test_speichern_ohne_anspruch_nimmt_die_regel(self):
        """Vorher: fest 30 Tage, egal was eingestellt war."""
        self.regel(28)
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038})
        self.assertEqual(self.anspruch(2038), 28.0)

    def test_regel_null_tage_bleibt_null(self):
        self.regel(0)
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038, "eigene_frei": ["2038-03-01"]})
        self.assertEqual(self.anspruch(2038), 0.0)

    def test_eigener_wert_hat_vorrang(self):
        """Ein Speichern ohne anspruch (nur Übertrag) setzt einen eigenen Wert nicht zurück."""
        self.regel(28)
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038, "anspruch": 25})
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038, "uebertrag": 2})
        self.assertEqual((self.anspruch(2038), self.db.jahr_einstellung(2038)["uebertrag"]), (25.0, 2.0))

    def test_leerer_uebertrag_ist_ein_fehler_und_laesst_den_wert_stehen(self):
        """Übertrag "" (leeres Feld) lehnt der Dienst ab wie beim Anspruch; nur null heißt automatisch. Der Wert von Hand bleibt."""
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038, "uebertrag": 3})
        with self.assertRaises(Fehler):
            routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038, "uebertrag": ""})
        self.assertEqual(self.db.jahr_einstellung(2038)["uebertrag"], 3.0)
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038, "uebertrag": None})
        self.assertIsNone(self.db.jahr_einstellung(2038)["uebertrag"])

    def test_regelversion_ab_jahresanfang_im_schaltjahr(self):
        """Regel 28 ab 01.01.2040 (Schaltjahr): 2039 bleibt bei 30, 2040 hat 28."""
        self.regel(28, "ab_datum", date(2040, 1, 1))
        self.assertEqual((self.anspruch(2039), self.anspruch(2040)), (30.0, 28.0))

    def test_jahreswechsel_uebertrag_aus_der_regel(self):
        """Regel 28, 2037 drei Urlaubstage (Mo 5., Mi 7., Do 8.1.2037; der 6.1. ist in Bayern Feiertag): Übertrag nach 2038 = 28 - 3 = 25, verfügbar 28 + 25 = 53."""
        self.regel(28)
        for t in (5, 7, 8):
            self.db.tag_setzen(date(2037, 1, t), 0, 0, "urlaub", "")
        u = bericht.urlaub_stand(self.db, 2038)
        self.assertEqual((u["anspruch"], u["uebertrag"], u["rest"]), (28.0, 25.0, 53.0))

    def test_teilzeit_abschnitt_kuerzt_den_anspruch_nicht(self):
        """Die App kürzt den Anspruch bei Teilzeit nicht; die Regel gilt unverändert."""
        self.regel(28)
        self.db.abschnitt_speichern(Abschnitt(date(2038, 1, 1), date(2038, 6, 30), 20.0, "teilzeit"))
        self.assertEqual(bericht.urlaub_stand(self.db, 2038)["anspruch"], 28.0)

    def test_angesparter_urlaub_kommt_zur_regel_dazu(self):
        """Regel 28, Konto aus 2037 mit 4 Tagen: Anspruch 28, das Konto bleibt getrennt und nutzbar."""
        self.regel(28)
        self.db.konto_setzen(2037, 4)
        u = bericht.urlaub_stand(self.db, 2038)
        self.assertEqual(u["anspruch"], 28.0)
        self.assertEqual([(k["herkunft"], k["tage"], k["nutzbar"]) for k in u["konten"]], [(2037, 4.0, True)])


# Tests aus der Mutationsprobe vom 19.11.2026 (Urlaub und Planung). Jeder Test ist auf dem unveränderten Code grün und mit den genannten Mutanten rot; die erwarteten Werte sind von Hand gerechnet.
#
# Kalender, von Hand: Der 01.01.2000 war ein Samstag. Bis zum 01.01.2038 sind es 38 Jahre mit 10 Schalttagen (2000 bis 2036),
# also 38 x 365 + 10 = 13880 Tage = 1982 Wochen + 6 Tage: Der 01.01.2038 ist ein Freitag. 31 + 28 = 59 Tage = 8 Wochen + 3 Tage später:
# Der 01.03.2038 ist ein Montag. 2038 und 2039 haben 365 Tage: 01.01.2039 Samstag, 01.01.2040 Sonntag.
# Ostern 2038 (Gauß): a = 5, b = 2, c = 1, M = 24, N = 5, d = (19 x 5 + 24) mod 30 = 29, e = (4 + 4 + 174 + 5) mod 7 = 5,
# Ostersonntag = 22 + 29 + 5 = 56. März = 25.04.2038. Karfreitag 23.04., Ostermontag 26.04.
# Faschingsdienstag 09.03.2038 (47 Tage vor Ostern) ist kein freier Tag, er zählt als Werktag.
# Regeln ab Werk (konfig.STANDARD): Bayern, 24.12. und 31.12. frei, 30 Urlaubstage, 20 Gleittage, 10 Familientage je Jahr.
MO = date(2038, 3, 1)          # Montag (Herleitung oben)
HEUTE = MO                     # fester heutiger Tag für die Planung


def tag(n: int) -> date:
    """Der Tag n Tage nach Montag, 01.03.2038."""
    return MO + timedelta(days=n)


class MitFrischerDatenbank(unittest.TestCase):
    """Leere Wegwerf-Datenbank und die Regeln ab Werk, damit kein anderer Test die Grenzen (20 Gleittage, Feiertage) verstellt."""

    def setUp(self):
        """Regeln zurücksetzen (auch nach dem Test) und eine neue Datenbank in einem eigenen Ordner anlegen."""
        self.db = vorlage.standard_db(self)

    def vorschau(self, art, von, bis):
        """Vorschau der Planung mit dem festen heutigen Tag 01.03.2038."""
        return planung.vorschau(self.db, art, von, bis, heute=HEUTE)


class UrlaubKontenGrenzen(MitFrischerDatenbank):
    """Grenzen der Konten für angesparten Urlaub und die Vorgabe für den Anspruch."""

    def test_konto_mit_null_tagen_ist_erlaubt(self):
        """Ein Konto darf 0 bis 15 Tage haben: 0 und 0,5 sind gültig, erst -0,5 ist ein Fehler (urlaub-019, urlaub-023)."""
        pruefe_konto(2026, 0)
        pruefe_konto(2026, 0.5)
        with self.assertRaises(ValueError):
            pruefe_konto(2026, -0.5)

    def test_konto_auf_null_setzen_loescht_es(self):
        """Urlaub speichern mit einem Konto von 0 Tagen löscht das Konto, statt einen Fehler zu melden (urlaub-019, urlaub-023).
        Vorher: Konto 2037 mit 4 Tagen. Nachher: kein Konto."""
        self.db.konto_setzen(2037, 4)
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038, "anspruch": 30, "konten": [{"herkunft": 2037, "tage": 0}]})
        self.assertEqual([k.herkunft for k in self.db.konten()], [])

    def test_konto_aus_kuenftigem_jahr_ist_noch_nicht_nutzbar(self):
        """Nutzbar im Herkunftsjahr und in den drei Folgejahren: Ein Konto mit Herkunft 2028 gibt es 2027 noch nicht (urlaub-037).
        2027 - 2028 = -1 liegt nicht in 0 bis 3; 2028 (0) und 2031 (3) sind nutzbar, 2032 (4) nicht mehr."""
        konten = [Konto(2028, 5)]
        self.assertEqual(angespart_verfuegbar(konten, 2027, {}), {})
        self.assertEqual([angespart_verfuegbar(konten, j, {}) for j in (2028, 2031, 2032)], [{2028: 5}, {2028: 5}, {}])

    def test_anspruch_ohne_angabe_ist_30_tage(self):
        """Urlaub speichern ohne Feld anspruch: es gilt die Regel „Urlaubstage pro Jahr“, ab Werk 30 Tage (Zählregeln: Urlaub 30 Tage)
        (urlaub-002, urlaub-003)."""
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2038})
        self.assertEqual(self.db.jahr_einstellung(2038)["anspruch"], 30)


class PlanungWerktage(MitFrischerDatenbank):
    """Welche Tage die Planung einträgt: nur Werktage, die nicht frei und nicht schon belegt sind."""

    def test_feiertage_werden_nicht_geplant(self):
        """Urlaub Mo 19.04. bis Fr 30.04.2038: 2 Wochen x 5 = 10 Werktage, minus Karfreitag 23.04. und Ostermontag 26.04. = 8
        (planung-018, planung-020)."""
        v = self.vorschau("urlaub", date(2038, 4, 19), date(2038, 4, 30))
        self.assertEqual(v["neu"], ["2038-04-" + t for t in ("19", "20", "21", "22", "27", "28", "29", "30")])

    def test_eigener_freier_tag_wird_nicht_geplant(self):
        """Eigener freier Tag Mi 03.03.2038: Mo 01.03. bis Fr 05.03. sind 5 Werktage minus 1 = 4 (planung-008, planung-028)."""
        self.db.jahr_setzen(2038, 30, [date(2038, 3, 3)])
        v = self.vorschau("urlaub", MO, tag(4))
        self.assertEqual(v["neu"], ["2038-03-01", "2038-03-02", "2038-03-04", "2038-03-05"])

    def test_tage_mit_arbeitszeit_werden_uebersprungen(self):
        """Mo 08.03.2038 nur Homeoffice 8 h, Mi 10.03. nur Büro 8 h, Urlaub Mo bis Fr geplant: eingetragen würden nur Di, Do, Fr.
        Mo und Mi bleiben, sonst überschriebe das Eintragen die erfasste Zeit mit Urlaub (planung-095, planung-096)."""
        self.db.tag_setzen(date(2038, 3, 8), 480, 0, "", "")
        self.db.tag_setzen(date(2038, 3, 10), 0, 480, "", "")
        v = self.vorschau("urlaub", date(2038, 3, 8), date(2038, 3, 12))
        self.assertEqual(v["neu"], ["2038-03-09", "2038-03-11", "2038-03-12"])
        self.assertEqual([u["datum"] for u in v["uebersprungen"]], ["2038-03-08", "2038-03-10"])

    def test_tag_mit_nur_notiz_gilt_als_frei_und_grund_je_tag(self):
        """Mo 01.03.2038 HO 4 h, Di 02.03. Büro 4 h, Mi 03.03. Krank, Do 04.03. nur eine Notiz, Fr 05.03. schon Urlaub.
        Urlaub Mo bis Fr: neu nur Do (die Notiz allein belegt den Tag nicht, das Eintragen gibt sie mit), Fr zählt als „schon“,
        Mo bis Mi übersprungen mit Grund (Mutationsprobe planung-093, -095, -096 und die Texte in Zeile „uebersprungen“)."""
        self.db.tag_setzen(date(2038, 3, 1), 240, 0, "", "")
        self.db.tag_setzen(date(2038, 3, 2), 0, 240, "", "")
        self.db.tag_setzen(date(2038, 3, 3), 0, 0, "krank", "")
        self.db.tag_setzen(date(2038, 3, 4), 0, 0, "", "nur eine Notiz")
        self.db.tag_setzen(date(2038, 3, 5), 0, 0, "urlaub", "")
        v = self.vorschau("urlaub", MO, tag(4))
        self.assertEqual((v["neu"], v["schon"]), (["2038-03-04"], 1))
        self.assertEqual(v["uebersprungen"], [{"datum": "2038-03-01", "grund": "schon eingetragen: Arbeitszeit"},
                                              {"datum": "2038-03-02", "grund": "schon eingetragen: Arbeitszeit"},
                                              {"datum": "2038-03-03", "grund": "schon eingetragen: Krank"}])


class PlanungGrenzen(MitFrischerDatenbank):
    """Zeitraum: heute ist erlaubt, gestern nicht; Abstand von Von bis Bis höchstens 400 Tage; Jahre in Zeitfolge."""

    def test_heute_darf_geplant_werden_vorher_nicht(self):
        """Geplant werden heutige und künftige Tage: von = heute (Mo 01.03.2038) geht (planung-050).
        Von = Fr 26.02.2038 liegt vor dem übergebenen heutigen Tag und ist ein Fehler (planung-064: heute darf nicht ignoriert werden)."""
        self.assertEqual(self.vorschau("urlaub", HEUTE, HEUTE)["neu"], ["2038-03-01"])
        with self.assertRaises(planung.PlanFehler):
            self.vorschau("urlaub", date(2038, 2, 26), HEUTE)

    def test_abstand_400_tage_ja_401_nein(self):
        """Von 01.03.2038 plus 400 Tage (365 bis 01.03.2039, 31 bis 01.04., 4 bis 05.04.2039) geht noch,
        plus 401 Tage (06.04.2039) ist ein Fehler (planung-054, -056, -058, -059)."""
        self.assertEqual(self.vorschau("urlaub", MO, tag(400))["bis"], "2039-04-05")
        with self.assertRaises(planung.PlanFehler):
            self.vorschau("urlaub", MO, tag(401))

    def test_jahre_in_zeitfolge(self):
        """Di 27.12.2039 bis Fr 06.01.2040: die Jahre stehen in der Reihenfolge 2039, 2040 (planung-104)."""
        v = self.vorschau("urlaub", date(2039, 12, 27), date(2040, 1, 6))
        self.assertEqual([j["jahr"] for j in v["jahre"]], [2039, 2040])

    def _fehler(self, art, von, bis):
        """Text des PlanFehlers der Vorschau."""
        with self.assertRaises(planung.PlanFehler) as f:
            self.vorschau(art, von, bis)
        return str(f.exception)

    def test_fehlertexte(self):
        """Die vier Meldungen der Prüfung wörtlich: unbekannte Art (mit allen planbaren Arten, „Kind krank“ ist nicht planbar),
        Von nach Bis, Von vor heute, mehr als 400 Tage (Mutationsprobe planung :38 bis :45)."""
        self.assertEqual(self._fehler("kind_krank", MO, MO),
                         "Unbekannte Art. Möglich: urlaub, angespart, gleittag, familientag, sonderurlaub_tag")
        self.assertEqual(self._fehler("urlaub", tag(1), MO), "„von“ liegt nach „bis“")
        self.assertEqual(self._fehler("urlaub", tag(-1), MO), "Geplant werden können nur heutige und künftige Tage")
        self.assertEqual(self._fehler("urlaub", MO, tag(401)), "Zeitraum höchstens etwa ein Jahr")

    def test_arten_titel_und_antwortform(self):
        """Planbare Arten mit Titel und die Schlüssel der Antwort, die die Seite Urlaub liest (Mutationsprobe planung :11, test_form)."""
        self.assertEqual(planung.PLAN_ARTEN, {"urlaub": "Erholungsurlaub", "angespart": "Angesparter Urlaub", "gleittag": "Gleittag",
                                              "familientag": "Familientag", "sonderurlaub_tag": "Sonderurlaub"})
        v = self.vorschau("urlaub", MO, MO)
        self.assertEqual(set(v), {"art", "titel", "von", "bis", "neu", "schon", "uebersprungen", "jahre", "gesperrt"})
        self.assertEqual((v["art"], v["titel"], v["von"], v["bis"]), ("urlaub", "Erholungsurlaub", "2038-03-01", "2038-03-01"))
        self.assertEqual(set(v["jahre"][0]), {"jahr", "neu", "bezeichnung", "vor", "nach", "warnung", "gesperrt", "bleiben"})

    def test_zahl_fuer_die_anzeige(self):
        """Ganze Zahlen ohne Komma, halbe mit Dezimalkomma, auch negativ (zeit.fmt_zahl)."""
        self.assertEqual([fmt_zahl(x) for x in (2, 2.0, 1.5, -0.5)], ["2", "2", "1,5", "-0,5"])


class PlanungSperre(MitFrischerDatenbank):
    """Wann die Planung sperrt (Gleittage 20, Familientage 10, angesparter Urlaub je Konto) und wann sie nur warnt (Urlaub)."""

    def test_urlaub_ueber_dem_rest_warnt_nur(self):
        """Erholungsurlaub: Anspruch 30, leere Datenbank, also Rest 30. Mo 01.03. bis Mo 12.04.2038 sind
        23 Werktage im März (5 + 5 + 5 + 5 + 3) + 2 (Do 01.04., Fr 02.04.) + 5 (05. bis 09.04.) + 1 (Mo 12.04.) = 31, kein Feiertag davor.
        30 - 31 = -1: Warnung, aber keine Sperre (planung-120, planung-155)."""
        v = self.vorschau("urlaub", MO, date(2038, 4, 12))
        j = v["jahre"][0]
        self.assertEqual((j["neu"], j["vor"], j["nach"], j["warnung"]), (31, 30, -1, "Erholungsurlaub: 1 Tag zu viel geplant"))
        self.assertEqual((j["gesperrt"], v["gesperrt"]), (False, False))

    def test_gleittage_genau_aufgebraucht(self):
        """20 Gleittage je Jahr. Mo 01.03. bis Fr 26.03.2038 = 4 Wochen x 5 = 20 Tage: 20 - 20 = 0, keine Warnung, keine Sperre
        (planung-147, -149, -153, -154)."""
        v = self.vorschau("gleittag", MO, date(2038, 3, 26))
        j = v["jahre"][0]
        self.assertEqual((j["neu"], j["vor"], j["nach"], j["warnung"], j["gesperrt"], v["gesperrt"]), (20, 20, 0, "", False, False))

    def test_ein_gleittag_zu_viel(self):
        """21 Gleittage (bis Mo 29.03.2038): 20 - 21 = -1, gesperrt (planung-150)."""
        v = self.vorschau("gleittag", MO, date(2038, 3, 29))
        j = v["jahre"][0]
        self.assertEqual((j["neu"], j["nach"], j["gesperrt"], v["gesperrt"]), (21, -1, True, True))

    def test_ein_jahr_reicht_nicht_sperrt_alles(self):
        """Gleittage über den Jahreswechsel, Mi 01.12.2038 bis Mo 03.01.2039. Dezember 2038: 01. bis 03. (3) + 06. bis 10. (5)
        + 13. bis 17. (5) + 20. bis 23. (4, Fr 24.12. ist frei) + 27. bis 30. (4, Fr 31.12. ist frei) = 21, einer mehr als 20.
        2039: nur Mo 03.01. = 1, also 20 - 1 = 19. Ein gesperrtes Jahr sperrt die ganze Planung (planung-159)."""
        v = self.vorschau("gleittag", date(2038, 12, 1), date(2039, 1, 3))
        self.assertEqual([(j["jahr"], j["neu"], j["nach"], j["gesperrt"]) for j in v["jahre"]], [(2038, 21, -1, True), (2039, 1, 19, False)])
        self.assertTrue(v["gesperrt"])

    def test_familientage_aus(self):
        """Familientage sind ab Werk aus: Die Planung meldet einen Fehler (planung-130, planung-136)."""
        with self.assertRaises(planung.PlanFehler):
            self.vorschau("familientag", MO, MO)

    def test_familientage_aus_nennt_den_weg_bis_erweitert(self):
        """Die Meldung nennt den ganzen Weg zum Schalter: Urlaub-Seite, dann „Erweitert“ (aufbau.md „Texte mit Wegen“).
        Den Namen der Seite liefert konfig.urlaub_seite(); er wird hier nicht fest geschrieben, weil er sich mit dem Modul Gleittage ändert."""
        with self.assertRaises(planung.PlanFehler) as f:
            self.vorschau("familientag", MO, MO)
        self.assertEqual(str(f.exception),
                         f"Familientage sind für 2038 nicht aktiviert (unter „{konfig.urlaub_seite()} → Erweitert“ einschalten)")

    def test_familientage_an_und_zu_viele(self):
        """Familientage 2038 eingeschaltet, höchstens 10. Mo 01.03. bis Mo 15.03.2038 = 5 + 5 + 1 = 11 Tage: 10 - 11 = -1, gesperrt
        (planung-132; kein Fehler trotz eingeschalteter Familientage: planung-136)."""
        self.db.meta_setzen("familientage_2038", "1")
        v = self.vorschau("familientag", MO, date(2038, 3, 15))
        j = v["jahre"][0]
        self.assertEqual((j["bezeichnung"], j["neu"], j["vor"], j["nach"], v["gesperrt"]), ("Familientage", 11, 10, -1, True))

    def test_angespart_reicht_nicht(self):
        """Konto 2037 mit 1,5 Tagen (nutzbar 2037 bis 2040), geplant Mo 01.03. und Di 02.03.2038 = 2 Tage. Buchbar ist nur 1 ganzer Tag
        (ur.buchbar, seit strang/planung): 1 Tag fehlt, „nach“ = -1, gesperrt (planung-124, -140, -161, -163)."""
        self.db.konto_setzen(2037, 1.5)
        v = self.vorschau("angespart", MO, tag(1))
        j = v["jahre"][0]
        self.assertEqual((j["bezeichnung"], j["neu"], j["vor"], j["nach"], v["gesperrt"]), ("Angesparter Urlaub", 2, 1.5, -1, True))
        self.assertEqual(j["warnung"], "Angesparter Urlaub: 2 Tage geplant, nur 1 frei")

    def test_resturlaub_mit_dezimalkomma(self):
        """Anspruch 2038 1,5 Tage, geplant Mo 01.03. und Di 02.03.2038 = 2 Tage: 1,5 - 2 = -0,5, nur ein Hinweis (nicht gesperrt),
        Meldung mit Dezimalkomma (planung-163)."""
        self.db.jahr_setzen(2038, 1.5, [])
        v = self.vorschau("urlaub", MO, tag(1))
        j = v["jahre"][0]
        self.assertEqual((j["neu"], j["vor"], j["nach"], v["gesperrt"]), (2, 1.5, -0.5, False))
        self.assertEqual(j["warnung"], "Erholungsurlaub: 0,5 Tage zu viel geplant")


class PlanungZeitraeume(MitFrischerDatenbank):
    """Zusammenfassen der Plan-Tage zu Zeiträumen und Auswahl für den Kalender."""

    def urlaub(self, monat, *tage):
        """Trägt Urlaub an den genannten Tagen des Monats 2038 ein."""
        for t in tage:
            self.db.tag_setzen(date(2038, monat, t), 0, 0, "urlaub", "")

    def zeitraeume(self):
        """Die Zeiträume ab dem festen heutigen Tag als (von, bis, tage)."""
        return [(g["von"], g["bis"], g["tage"]) for g in planung.zeitraeume(self.db, heute=HEUTE)]

    def test_feiertage_unterbrechen_nicht(self):
        """Urlaub 19. bis 22.04. und 27. bis 30.04.2038; dazwischen nur Karfreitag, Wochenende und Ostermontag:
        ein Zeitraum mit 4 + 4 = 8 Tagen (planung-205)."""
        self.urlaub(4, 19, 20, 21, 22, 27, 28, 29, 30)
        self.assertEqual(self.zeitraeume(), [("2038-04-19", "2038-04-30", 8)])

    def test_gearbeiteter_freitag_trennt_und_heute_zaehlt(self):
        """Urlaub Mo 01.03. bis Do 04.03. und Mo 08.03.2038, Fr 05.03. im Büro gearbeitet (8 h): zwei Zeiträume (planung-211);
        der heutige Tag 01.03. gehört dazu (planung-176)."""
        self.urlaub(3, 1, 2, 3, 4, 8)
        self.db.tag_setzen(date(2038, 3, 5), 0, 480, "", "")
        self.assertEqual(self.zeitraeume(), [("2038-03-01", "2038-03-04", 4), ("2038-03-08", "2038-03-08", 1)])

    def test_plan_tag_am_samstag_haengt_an(self):
        """Urlaub Fr 05.03. und (von Hand eingetragen) Sa 06.03.2038 folgen direkt aufeinander: ein Zeitraum 05.03. bis 06.03. (planung-201).
        Die Zahl der Tage bleibt hier ungeprüft: ob ein Urlaubs-Eintrag am Samstag als Tag zählt, legt dieser Test nicht fest."""
        self.urlaub(3, 5, 6)
        self.assertEqual([z[:2] for z in self.zeitraeume()], [("2038-03-05", "2038-03-06")])

    def test_auswahl_mit_letztem_tag(self):
        """Auswahl 01.03. bis 04.03.2038 liefert alle 4 Plan-Tage, auch den Bis-Tag (planung-251)."""
        self.urlaub(3, 1, 2, 3, 4)
        self.assertEqual([t.datum.day for t in planung.auswahl_tage(self.db, "2038-03-01_2038-03-04")], [1, 2, 3, 4])

    def test_zusammenfassen_ueber_freie_tage_und_trennen(self):
        """Heute Do 22.04.2038 (Ostern 25.04., Pfingstmontag 14.06.). Urlaub 21.04. liegt vor heute und fehlt. 22.04. und 27.04. hängen über
        Karfreitag, Wochenende und Ostermontag zusammen (2 Tage). Gleittag 28.04. ist eine andere Art, Urlaub 29.04. danach ein neuer Zeitraum.
        04.05. allein (Fr 30.04. und Mo 03.05. sind Arbeitstage). Fr 11.06. bis Di 15.06. über Wochenende und Pfingstmontag (2 Tage).
        Do 17.06. und Mo 21.06.: der Freitag dazwischen trennt (Mutationsprobe planung :93 bis :105)."""
        for d, art in ((date(2038, 4, 21), "urlaub"), (date(2038, 4, 22), "urlaub"), (date(2038, 4, 27), "urlaub"),
                       (date(2038, 4, 28), "gleittag"), (date(2038, 4, 29), "urlaub"), (date(2038, 5, 4), "urlaub"),
                       (date(2038, 6, 11), "urlaub"), (date(2038, 6, 15), "urlaub"), (date(2038, 6, 17), "urlaub"), (date(2038, 6, 21), "urlaub")):
            self.db.tag_setzen(d, 0, 0, art, "")
        z = planung.zeitraeume(self.db, heute=date(2038, 4, 22))
        self.assertEqual([(g["art"], g["titel"], g["von"], g["bis"], g["tage"]) for g in z], [
            ("urlaub", "Erholungsurlaub", "2038-04-22", "2038-04-27", 2), ("gleittag", "Gleittag", "2038-04-28", "2038-04-28", 1),
            ("urlaub", "Erholungsurlaub", "2038-04-29", "2038-04-29", 1), ("urlaub", "Erholungsurlaub", "2038-05-04", "2038-05-04", 1),
            ("urlaub", "Erholungsurlaub", "2038-06-11", "2038-06-15", 2), ("urlaub", "Erholungsurlaub", "2038-06-17", "2038-06-17", 1),
            ("urlaub", "Erholungsurlaub", "2038-06-21", "2038-06-21", 1)])
        self.assertEqual(set(z[0]), {"art", "titel", "von", "bis", "tage"})

    def test_auswahl_mehrere_bereiche_nur_plan_arten(self):
        """Auswahl 01.03. bis 01.03. und 03.03. bis 09.03.2038: Urlaub 01.03. und 03.03., Gleittag 08.03.; nicht 02.03. (außerhalb)
        und nicht 09.03. (Büro, keine Plan-Art) (Mutationsprobe planung :114 bis :120)."""
        for d, art in ((1, "urlaub"), (2, "urlaub"), (3, "urlaub"), (8, "gleittag"), (9, "")):
            self.db.tag_setzen(date(2038, 3, d), 0, 0 if art else 480, art, "")
        r = planung.auswahl_tage(self.db, "2038-03-01_2038-03-01,2038-03-03_2038-03-09")
        self.assertEqual([t.datum for t in r], [date(2038, 3, 1), date(2038, 3, 3), date(2038, 3, 8)])

    def test_auswahl_fehlertext(self):
        """Auswahl ohne „_“: PlanFehler mit lesbarer Meldung."""
        with self.assertRaises(planung.PlanFehler) as f:
            planung.auswahl_tage(self.db, "2038-03-01")
        self.assertEqual(str(f.exception), planung.AUSWAHL_FEHLER)


def nach_datum(liste: list) -> list:
    """Von Hand gezählte Vorschläge (erster, letzter Urlaubstag, Tage, von, bis, frei) in der Reihenfolge der Anzeige: nach von, bis, erstem Urlaubstag
    (Auftrag 29.11.2026, P13). Die Listen unten stehen weiter nach Güte, damit die Auswahl der besten nachvollziehbar bleibt."""
    return sorted(liste, key=lambda v: (v[3], v[4], v[0]))


class Brueckentage(unittest.TestCase):
    """Brückentage-Vorschlag (Wunsch 22.11.2026, erweitert 26.11.2026): Urlaubstage zwischen freien Blöcken, auch über mehrere Lücken, höchstens
    BRUECKE_URLAUB_MAX (6, bis 06.12.2026 10) je Vorschlag, mit benanntem freien Tag und mindestens BRUECKE_MIN_FAKTOR (2) freien Tagen je Urlaubstag, ohne dominierte
    Doppelungen; nach freien Tagen je Urlaubstag absteigend, dann mehr freie Tage, dann Datum. Kalender von Hand: Ostern 2026 am 05.04., 2027 am 28.03.;
    Christi Himmelfahrt Do 14.05.2026 / Do 06.05.2027, Pfingstmontag 25.05.2026 / 17.05.2027, Fronleichnam Do 04.06.2026 / Do 27.05.2027,
    Neujahr Do 01.01.2026 / Fr 01.01.2027, Hl. Drei Könige Di 06.01.2026 / Mi 06.01.2027, Allerheiligen So 01.11.2026 / Mo 01.11.2027;
    Bayern, 24.12. und 31.12. frei (ab Werk)."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def kurz(self, j, heute):
        """Vorschläge als (erster Urlaubstag, letzter Urlaubstag, Urlaubstage, von, bis, frei)."""
        return [(v["urlaub"][0], v["urlaub"][-1], v["tage"], v["von"], v["bis"], v["frei"]) for v in bericht.brueckentage(self.db, j, heute)]

    def planen(self, von, bis):
        """Erholungsurlaub von bis wie über die Urlaubsplanung (POST /api/planung) eintragen, heute 01.12.2026."""
        routen_zeiten.planen(self.db, "urlaub", planung.vorschau(self.db, "urlaub", von, bis, heute=date(2026, 12, 1)))

    def test_bayern_2026_ganzes_jahr(self):
        """Am 01.01.2026 alle 22 sinnvollen Vorschläge (von Hand gezählt). Ostern, Pfingsten mit Fronleichnam und die Woche vor Weihnachten
        (je 8 für 16) fallen seit 06.12.2026 weg (höchstens 6 Urlaubstage);
        Allerheiligen am Sonntag, 03.10. und 15.08. am Samstag bringen nichts; eine Woche ohne Feiertag (9 für 5) nie."""
        self.assertEqual(self.kurz(2026, date(2026, 1, 1)), nach_datum([
            ("2026-01-02", "2026-01-02", 1, "2025-12-31", "2026-01-04", 5),
            ("2026-01-05", "2026-01-05", 1, "2026-01-03", "2026-01-06", 4), ("2026-05-15", "2026-05-15", 1, "2026-05-14", "2026-05-17", 4),
            ("2026-06-05", "2026-06-05", 1, "2026-06-04", "2026-06-07", 4),
            ("2026-12-28", "2026-12-30", 3, "2026-12-24", "2027-01-03", 11), ("2026-01-02", "2026-01-05", 2, "2025-12-31", "2026-01-06", 7),
            ("2026-12-21", "2026-12-23", 3, "2026-12-19", "2026-12-27", 9), ("2026-12-21", "2026-12-30", 6, "2026-12-19", "2027-01-03", 16),
            ("2026-03-30", "2026-04-02", 4, "2026-03-28", "2026-04-06", 10), ("2026-04-07", "2026-04-10", 4, "2026-04-03", "2026-04-12", 10),
            ("2026-01-02", "2026-01-09", 5, "2025-12-31", "2026-01-11", 12),
            ("2026-01-05", "2026-01-09", 4, "2026-01-03", "2026-01-11", 9), ("2026-04-27", "2026-04-30", 4, "2026-04-25", "2026-05-03", 9),
            ("2026-05-11", "2026-05-15", 4, "2026-05-09", "2026-05-17", 9), ("2026-05-26", "2026-05-29", 4, "2026-05-23", "2026-05-31", 9),
            ("2026-06-01", "2026-06-05", 4, "2026-05-30", "2026-06-07", 9),
            ("2026-05-15", "2026-05-22", 6, "2026-05-14", "2026-05-25", 12), ("2026-05-04", "2026-05-08", 5, "2026-05-01", "2026-05-10", 10),
            ("2026-05-18", "2026-05-22", 5, "2026-05-16", "2026-05-25", 10),
            ("2026-01-07", "2026-01-09", 3, "2026-01-06", "2026-01-11", 6), ("2026-05-11", "2026-05-13", 3, "2026-05-09", "2026-05-14", 6),
            ("2026-06-01", "2026-06-03", 3, "2026-05-30", "2026-06-04", 6)]))

    def test_bayern_2027_ab_26_11_2026(self):
        """Folgejahr am 26.11.2026: alle 17 sinnvollen Vorschläge 2027 (von Hand gezählt, ohne die mit mehr als 6 Urlaubstagen), keiner dominiert einen anderen. Tage 2026 (28.–30.12.) sind nicht buchbar."""
        self.assertEqual(self.kurz(2027, date(2026, 11, 26)), nach_datum([
            ("2027-05-07", "2027-05-07", 1, "2027-05-06", "2027-05-09", 4), ("2027-05-28", "2027-05-28", 1, "2027-05-27", "2027-05-30", 4),
            ("2027-01-04", "2027-01-05", 2, "2026-12-31", "2027-01-06", 7), ("2027-01-04", "2027-01-08", 4, "2026-12-31", "2027-01-10", 11),
            ("2027-03-22", "2027-03-25", 4, "2027-03-20", "2027-03-29", 10), ("2027-03-30", "2027-04-02", 4, "2027-03-26", "2027-04-04", 10),
            ("2027-12-27", "2027-12-30", 4, "2027-12-24", "2028-01-02", 10), ("2027-01-07", "2027-01-08", 2, "2027-01-06", "2027-01-10", 5),
            ("2027-05-03", "2027-05-07", 4, "2027-05-01", "2027-05-09", 9), ("2027-05-18", "2027-05-21", 4, "2027-05-15", "2027-05-23", 9),
            ("2027-05-24", "2027-05-28", 4, "2027-05-22", "2027-05-30", 9), ("2027-11-02", "2027-11-05", 4, "2027-10-30", "2027-11-07", 9),
            ("2027-12-20", "2027-12-23", 4, "2027-12-18", "2027-12-26", 9),
            ("2027-05-07", "2027-05-14", 6, "2027-05-06", "2027-05-17", 12),
            ("2027-05-10", "2027-05-14", 5, "2027-05-08", "2027-05-17", 10), ("2027-10-25", "2027-10-29", 5, "2027-10-23", "2027-11-01", 10),
            ("2027-05-03", "2027-05-05", 3, "2027-05-01", "2027-05-06", 6), ("2027-05-24", "2027-05-26", 3, "2027-05-22", "2027-05-27", 6)]))

    def test_text_und_anlass(self):
        """Satz für die Karte: 1–2 Urlaubstage „am …“, ein Stück ab 3 Tagen „von … bis …“, mehrere Teilstücke in Klammern."""
        texte = {(v["urlaub"][0], v["urlaub"][-1]): v["text"] for v in bericht.brueckentage(self.db, 2027, date(2026, 11, 26))}
        self.assertEqual(texte["2027-05-07", "2027-05-07"], "Mit 1 Urlaubstag am Fr 07.05. hast du 4 Tage frei (Do 06.05. bis So 09.05., Christi Himmelfahrt)")
        self.assertEqual(texte["2027-01-07", "2027-01-08"], "Mit 2 Urlaubstagen am Do 07.01. und Fr 08.01. hast du 5 Tage frei (Mi 06.01. bis So 10.01., Heilige Drei Könige)")
        self.assertEqual(texte["2027-11-02", "2027-11-05"], "Mit 4 Urlaubstagen von Di 02.11. bis Fr 05.11. hast du 9 Tage frei (Sa 30.10. bis So 07.11., Allerheiligen)")
        self.assertEqual(texte["2027-05-03", "2027-05-07"],
                         "Mit 4 Urlaubstagen (Mo 03.–Mi 05.05. und Fr 07.05.) hast du 9 Tage frei (Sa 01.05. bis So 09.05., Christi Himmelfahrt)")
        self.assertIn("Mit 4 Urlaubstagen (Mo 04.–Di 05.01. und Do 07.–Fr 08.01.) hast du 11 Tage frei (Do 31.12. bis So 10.01.",
                      texte["2027-01-04", "2027-01-08"])

    def test_ab_heute_und_vergangene_jahre(self):
        """Im laufenden Jahr nur ab heute (heute selbst zählt), ein vergangenes Jahr hat keine Vorschläge."""
        r = self.kurz(2026, date(2026, 5, 15))
        self.assertIn(("2026-05-15", "2026-05-15", 1, "2026-05-14", "2026-05-17", 4), r)
        self.assertTrue(all(v[0] >= "2026-05-15" for v in r), r)
        self.assertEqual(self.kurz(2026, date(2027, 1, 1)), [])

    def test_jahreswechsel(self):
        """2025 am 01.12.: Mo 22.+Di 23.12. und Mo 29.+Di 30.12. je 9 Tage für 2, beide zusammen 13 für 4; mit der Woche davor (16 für 7, 20 für 9) mehr als 6 Urlaubstage;
        der Fr 02.01.2026 gehört zu 2026 und wird nicht vorgeschlagen."""
        self.assertEqual(self.kurz(2025, date(2025, 12, 1)), nach_datum([
            ("2025-12-22", "2025-12-23", 2, "2025-12-20", "2025-12-28", 9), ("2025-12-29", "2025-12-30", 2, "2025-12-24", "2026-01-01", 9),
            ("2025-12-22", "2025-12-30", 4, "2025-12-20", "2026-01-01", 13)]))

    def test_schaltjahr_eigener_freier_tag_am_29_februar(self):
        """Di 29.02.2028 als eigener freier Tag: Mo 28.02. bringt Sa 26.02. bis Di 29.02."""
        self.db.jahr_setzen(2028, 30, [date(2028, 2, 29)], {date(2028, 2, 29): "Schalttag"})
        v = [x for x in bericht.brueckentage(self.db, 2028, date(2028, 1, 1)) if x["urlaub"] == ["2028-02-28"]]
        self.assertEqual([(x["von"], x["bis"], x["frei"], x["anlass"]) for x in v], [("2028-02-26", "2028-02-29", 4, "Schalttag")])

    def test_eigener_freier_tag(self):
        """Eigener freier Tag Do 22.10.2026: Fr 23.10. wird vorgeschlagen."""
        self.db.jahr_setzen(2026, 30, [date(2026, 10, 22)], {date(2026, 10, 22): "Betriebsausflug"})
        self.assertIn(("2026-10-23", "2026-10-23", 1, "2026-10-22", "2026-10-25", 4), self.kurz(2026, date(2026, 10, 1)))

    def test_bundesland_berlin(self):
        """Berlin 2026: kein Hl. Drei Könige, kein Fronleichnam (Frauentag am So 08.03.): einzelne Brückentage nur Fr 02.01. und Fr 15.05."""
        konfig.aendern({"bundesland": "BE"}, "rueckwirkend")
        self.assertEqual([v[0] for v in self.kurz(2026, date(2026, 1, 1)) if v[2] == 1], ["2026-01-02", "2026-05-15"])

    def test_teilzeit_mo_bis_do(self):
        """Teilzeit Mo–Do (2025 und 2026): Freitage sind frei, aber Werktage; ein Vorschlag überspannt keinen solchen Freitag, weil das Blatt
        „Urlaub planen“ ihn als Urlaub buchen würde. Karfreitag am freien Freitag ist kein Anlass, Ostermontag schon;
        die Woche nach Fronleichnam (Mo–Do 08.–11.06.) bringt 11 Tage für 4."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 1, 1), date(2026, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.assertEqual(self.kurz(2026, date(2026, 1, 1)), nach_datum([
            ("2026-01-05", "2026-01-05", 1, "2025-12-31", "2026-01-06", 7), ("2026-01-05", "2026-01-08", 3, "2025-12-31", "2026-01-11", 12),
            ("2026-12-28", "2026-12-30", 3, "2026-12-24", "2027-01-03", 11),
            ("2026-04-07", "2026-04-09", 3, "2026-04-03", "2026-04-12", 10), ("2026-05-11", "2026-05-13", 3, "2026-05-08", "2026-05-17", 10),
            ("2026-05-26", "2026-05-28", 3, "2026-05-22", "2026-05-31", 10), ("2026-06-01", "2026-06-03", 3, "2026-05-29", "2026-06-07", 10),
            ("2026-12-21", "2026-12-23", 3, "2026-12-18", "2026-12-27", 10),
            ("2026-05-18", "2026-05-21", 4, "2026-05-14", "2026-05-25", 12), ("2026-01-07", "2026-01-08", 2, "2026-01-06", "2026-01-11", 6),
            ("2026-12-21", "2026-12-30", 6, "2026-12-18", "2027-01-03", 17), ("2026-03-30", "2026-04-02", 4, "2026-03-27", "2026-04-06", 11),
            ("2026-06-08", "2026-06-11", 4, "2026-06-04", "2026-06-14", 11)]))

    def test_planen_blatt_bucht_genau_die_urlaubstage(self):
        """Das Blatt „Urlaub planen“ bucht von erstem bis letztem Urlaubstag alle Werktage (planung._plan_tage): das müssen genau die Urlaubstage
        des Vorschlags sein, auch über mehrere Teilstücke; Vollzeit, Teilzeit Mo–Do und Di–Sa (Samstag als Arbeitstag)."""
        for tage in (None, "Mo,Di,Mi,Do", "Di,Mi,Do,Fr,Sa"):
            with self.subTest(tage=tage):
                self.setUp()
                if tage:
                    self.db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2027, 12, 31), 32.0, "teilzeit", tage))
                r = bericht.brueckentage(self.db, 2027, date(2026, 11, 26))
                self.assertTrue(r)
                for v in r:
                    von, bis = date.fromisoformat(v["urlaub"][0]), date.fromisoformat(v["urlaub"][-1])
                    self.assertEqual([d.isoformat() for d in planung._plan_tage(self.db, "urlaub", von, bis)], v["urlaub"], v["text"])

    def test_elternzeit_ohne_arbeitstage(self):
        """Elternzeit (0 h) 11.05. bis 31.05.2026: der 15.05. ist kein Arbeitstag, also kein Vorschlag."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 5, 11), date(2026, 5, 31), 0.0, "elternzeit", ""))
        self.assertFalse([v for v in bericht.brueckentage(self.db, 2026, date(2026, 5, 1)) if "2026-05-15" in v["urlaub"]])

    def test_elternzeit_trennt(self):
        """Elternzeit (0 h) Di 27.04. bis Sa 26.06.2027: kein Vorschlag reicht in die Elternzeit (Tage ohne Arbeit sind kein Gewinn), Mo 26.04. kommt nicht."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 27), date(2027, 6, 26), 0.0, "elternzeit", ""))
        r = self.kurz(2027, date(2027, 1, 1))
        self.assertTrue(r)
        self.assertFalse([v for v in r if v[3] <= "2027-06-26" and v[4] >= "2027-04-27"], r)

    def test_teilzeit_feiertag_am_freien_tag_ist_kein_anlass(self):
        """Teilzeit nur Di und Do (2026): Allerheiligen am So 01.11. macht keinen Arbeitstag frei, also kein Vorschlag im Herbst."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 16.0, "teilzeit", "Di,Do"))
        self.assertEqual([v for v in self.kurz(2026, date(2026, 10, 1)) if v[0] < "2026-12-01"], [])

    def test_samstag_als_arbeitstag_nicht_vorgeschlagen(self):
        """Arbeitstage Di bis Sa (2026): Urlaub gibt es nur an Werktagen (Mo–Fr), ein Samstag wird nie vorgeschlagen."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 40.0, "normal", "Di,Mi,Do,Fr,Sa"))
        r = bericht.brueckentage(self.db, 2026, date(2026, 1, 1))
        self.assertTrue(r)
        self.assertFalse([d for v in r for d in v["urlaub"] if date.fromisoformat(d).weekday() >= 5], r)
        # Sa 03.10.2026 ist ohnehin frei (Soll nur Mo–Fr), spart also keinen Arbeitstag: Di 29.09.–Fr 02.10. ist nur eine Woche Urlaub
        self.assertFalse([v["text"] for v in r if "Tag der Dt. Einheit" in v["anlass"]], r)

    def test_schon_eingetragen_verschwindet(self):
        """Urlaub am 15.05.2026 schon eingetragen (Entscheidung des Entwicklers 06.12.2026: belegte Vorschläge verschwinden): weder Fr 15.05.
        noch Mo 11.–Fr 15.05. erscheint, der 05.06. bleibt „offen“."""
        self.db.tag_setzen(date(2026, 5, 15), 0, 0, "urlaub", "")
        r = bericht.brueckentage(self.db, 2026, date(2026, 5, 1))
        self.assertFalse([v for v in r if "2026-05-15" in v["urlaub"]], r)
        self.assertIn(("2026-06-05", "2026-06-05", "offen"), [(v["urlaub"][0], v["urlaub"][-1], v["status"]) for v in r])

    def test_jede_freie_art_belegt(self):
        """Jede ganztägige Abwesenheit (Urlaub, Angespart, Gleittag, Familientag, Sonderurlaub), auch mit 0 Minuten, belegt den Tag."""
        for art in ("urlaub", "angespart", "gleittag", "familientag", "sonderurlaub_tag"):
            with self.subTest(art=art):
                self.setUp()
                self.db.tag_setzen(date(2026, 5, 15), 0, 0, art, "")
                self.assertFalse([v for v in bericht.brueckentage(self.db, 2026, date(2026, 5, 1)) if "2026-05-15" in v["urlaub"]])

    def test_plan_ueber_jahreswechsel(self):
        """Geplant Mi 23.12.2026–Fr 08.01.2027 (Beispiel am Gerät): 2026 fehlen Heiligabend Mo 21.–Mi 23.12. und Mo 28.–Mi 30.12. samt allen
        Vorschlägen mit einem dieser Tage, 2027 alle mit einem Urlaubstag bis 08.01.; Vorschläge ohne geplanten Tag bleiben."""
        vorher = self.kurz(2026, date(2026, 12, 1))
        self.planen(date(2026, 12, 23), date(2027, 1, 8))
        r26, r27 = bericht.brueckentage(self.db, 2026, date(2026, 12, 1)), bericht.brueckentage(self.db, 2027, date(2026, 12, 1))
        self.assertTrue([v for v in vorher if v[0] <= "2026-12-23" <= v[1] or "2026-12-28" <= v[1]], vorher)
        self.assertFalse([v for v in r26 if any(d >= "2026-12-23" for d in v["urlaub"])], r26)
        self.assertFalse([v for v in r27 if any(d <= "2027-01-08" for d in v["urlaub"])], r27)
        self.assertTrue(r27)

    def test_plan_nur_im_folgejahr_laesst_dezember(self):
        """Geplant nur Mo 04.–Di 05.01.2027: der Dezember-Vorschlag Mo 28.–Mi 30.12.2026 bleibt (seine Urlaubstage sind frei)."""
        self.planen(date(2027, 1, 4), date(2027, 1, 5))
        self.assertIn(("2026-12-28", "2026-12-30"), [(v["urlaub"][0], v["urlaub"][-1]) for v in bericht.brueckentage(self.db, 2026, date(2026, 12, 1))])

    def test_arbeitszeit_und_krank_sperren_weiter(self):
        """Arbeitszeit oder Krank an einem Tag: kein Vorschlag enthält oder überspannt ihn (wie bisher), der 05.06. bleibt."""
        for art, ho in (("", 480), ("krank", 0)):
            with self.subTest(art=art):
                self.setUp()
                self.db.tag_setzen(date(2026, 5, 15), ho, 0, art, "")
                r = self.kurz(2026, date(2026, 5, 1))
                self.assertFalse([v for v in r if v[0] <= "2026-05-15" <= v[1]], r)
                self.assertIn(("2026-06-05", "2026-06-05", 1, "2026-06-04", "2026-06-07", 4), r)

    def test_sortiert_begrenzt(self):
        """Mehr Kandidaten als BRUECKE_ANZAHL (viele eigene freie Tage 2026, je Do): höchstens so viele, nach Datum sortiert, je 1 bis BRUECKE_URLAUB_MAX Urlaubstage."""
        donnerstage = [date(2026, 7, 2) + timedelta(weeks=w) for w in range(12)]
        self.db.jahr_setzen(2026, 30, donnerstage, {})
        r = bericht.brueckentage(self.db, 2026, date(2026, 1, 1))
        self.assertEqual(len(r), ur.BRUECKE_ANZAHL)
        schluessel = [(v["von"], v["bis"], v["urlaub"][0]) for v in r]                    # angezeigt nach Datum (Auftrag 29.11.2026, P13)
        self.assertEqual(schluessel, sorted(schluessel))
        self.assertTrue(all(1 <= v["tage"] <= ur.BRUECKE_URLAUB_MAX and v["frei"] >= ur.BRUECKE_MIN_FAKTOR * v["tage"] for v in r))

    def test_modul_urlaub_aus(self):
        """Modul Urlaub aus: keine Vorschläge."""
        konfig.aendern({"module_aus": ["urlaub"]}, "ueberall")
        self.assertEqual(bericht.brueckentage(self.db, 2026, date(2026, 1, 1)), [])


class BrueckentageAnzeige(unittest.TestCase):
    """Felder je Vorschlag für die Karte (Auftrag 05.12.2026): name (erster benannter Tag im Zeitraum), zeitraum (Urlaubstage mit Wochentag),
    sterne nach geschenkten Tagen je Urlaubstag (ur.BRUECKE_STERNE, seit 13.12.2026; vorher freie Tage je Urlaubstag), rang (Güte wie der Kern, 0 = bester) und status (offen oder
    ueber_rest: mehr Urlaubstage als der Rest des Erholungsurlaubs; schon belegte Vorschläge kommen nicht vor). Kalender von Hand wie in Brueckentage."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def je_tage(self, j, heute, rest=None):
        """Vorschläge als {(erster, letzter Urlaubstag): Vorschlag}."""
        return {(v["urlaub"][0], v["urlaub"][-1]): v for v in bericht.brueckentage(self.db, j, heute, rest=rest)}

    def test_felder_einzelner_brueckentag(self):
        """Fr 07.05.2027 nach Christi Himmelfahrt: 1 Urlaubstag, 4 frei, drei Sterne, offen; die alten Felder bleiben."""
        v = self.je_tage(2027, date(2026, 11, 26))["2027-05-07", "2027-05-07"]
        self.assertEqual((v["name"], v["zeitraum"], v["tage"], v["frei"], v["sterne"], v["status"]), ("Christi Himmelfahrt", "Fr 07.05.", 1, 4, 3, "offen"))
        self.assertTrue(v["text"].startswith("Mit 1 Urlaubstag am Fr 07.05."))

    def test_rang_nach_guete(self):
        """rang wie der Kern (seit 13.12.2026 nach geschenkten Tagen je Urlaubstag): zuerst 3 geschenkt für 2 am Jahreswechsel, dann je 1 für 1
        (07.05. vor 28.05., gleich lange Blöcke, nach Datum)."""
        r = self.je_tage(2027, date(2026, 11, 26))
        self.assertEqual([r[k]["rang"] for k in (("2027-01-04", "2027-01-05"), ("2027-05-07", "2027-05-07"), ("2027-05-28", "2027-05-28"))], [0, 1, 2])
        self.assertEqual(sorted(v["rang"] for v in r.values()), list(range(len(r))))

    def test_sterne_grenzen(self):
        """Grenzen genau (geschenkt je Urlaubstag, 2026 am 01.01.): 1 für 1 und 3 für 2 drei Sterne, 2 für 3 und genau 2 für 4 zwei, 1 für 3 einer."""
        r = self.je_tage(2026, date(2026, 1, 1))
        faelle = {("2026-05-15", "2026-05-15"): 3, ("2026-01-02", "2026-01-05"): 3, ("2026-12-21", "2026-12-23"): 2,
                  ("2026-03-30", "2026-04-02"): 2, ("2026-01-07", "2026-01-09"): 1}
        self.assertEqual({k: r[k]["sterne"] for k in faelle}, faelle)

    def test_jahreswechsel_24_12_bis_3_1(self):
        """Mo 28.–Mi 30.12.2026 bringt Do 24.12.2026 bis So 03.01.2027 (11 für 3): Name ist Silvester (Abstand 1 zum letzten Urlaubstag,
        Heiligabend 4), Zeitraum über die Teilstücke; 4 geschenkt (24., 25., 31.12., 01.01.) für 3 Urlaubstage, drei Sterne."""
        v = self.je_tage(2026, date(2026, 12, 1))["2026-12-28", "2026-12-30"]
        self.assertEqual((v["name"], v["zeitraum"], v["von"], v["bis"], v["sterne"]), ("Silvester", "Mo 28.12.–Mi 30.12.", "2026-12-24", "2027-01-03", 3))

    def test_mehrere_namen_gleichstand_spaeterer(self):
        """Zwei Teilstücke mit eigenen freien Tagen Mi 10.11. „Ausflug“ und Do 11.11.2027 „Martini“ dazwischen, je 1 Tag entfernt (Ostern 2027
        mit 8 Urlaubstagen fällt seit 06.12.2026 weg): Hauptname ist der spätere (Martini), anlass nennt weiter alle."""
        self.db.jahr_setzen(2027, 30, [date(2027, 11, 10), date(2027, 11, 11)], {date(2027, 11, 10): "Ausflug", date(2027, 11, 11): "Martini"})
        v = self.je_tage(2027, date(2026, 11, 26))["2027-11-08", "2027-11-12"]
        self.assertEqual((v["name"], v["anlass"], v["zeitraum"]), ("Martini", "Ausflug, Martini", "Mo 08.–Di 09.11. und Fr 12.11."))

    def test_schaltjahr(self):
        """Di 29.02.2028 als eigener freier Tag „Schalttag“: Mo 28.02. mit Namen, 4 für 1."""
        self.db.jahr_setzen(2028, 30, [date(2028, 2, 29)], {date(2028, 2, 29): "Schalttag"})
        v = self.je_tage(2028, date(2028, 1, 1))["2028-02-28", "2028-02-28"]
        self.assertEqual((v["name"], v["zeitraum"], v["sterne"], v["status"]), ("Schalttag", "Mo 28.02.", 3, "offen"))

    def test_teilzeit_zeitraum_ohne_freien_freitag(self):
        """Teilzeit Mo–Do: Di 26.–Do 28.05.2026 bringt Fr 22.05. bis So 31.05. (10 für 3), aber nur Pfingstmontag geschenkt: ein Stern."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 1, 1), date(2026, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        v = self.je_tage(2026, date(2026, 1, 1))["2026-05-26", "2026-05-28"]
        self.assertEqual((v["name"], v["zeitraum"], v["frei"], v["sterne"]), ("Pfingstmontag", "Di 26.05.–Do 28.05.", 10, 1))

    def test_elternzeit_grenze_alle_offen(self):
        """Elternzeit (0 h) ab Di 27.04.2027: Vorschläge davor tragen ganz normale Felder, keiner liegt in der Elternzeit."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 27), date(2027, 6, 26), 0.0, "elternzeit", ""))
        r = self.je_tage(2027, date(2027, 1, 1), rest=30)
        self.assertTrue(r)
        self.assertEqual({v["status"] for v in r.values()}, {"offen"})
        self.assertFalse([v for v in r.values() if v["von"] <= "2027-06-26" and v["bis"] >= "2027-04-27"])

    def test_status_resturlaub(self):
        """Rest des Erholungsurlaubs 1: ein Tag offen, drei Tage „ueber_rest“; ohne rest kein Vergleich; 0 Tage Rest: alles offene darüber."""
        r = self.je_tage(2026, date(2026, 5, 1), rest=1)
        self.assertEqual((r["2026-05-15", "2026-05-15"]["status"], r["2026-05-11", "2026-05-15"]["status"]), ("offen", "ueber_rest"))
        self.assertEqual({v["status"] for v in self.je_tage(2026, date(2026, 12, 1)).values()}, {"offen"})
        self.assertEqual({v["status"] for v in self.je_tage(2026, date(2026, 12, 1), rest=0).values()}, {"ueber_rest"})

    def test_belegt_ueber_rest_verschwindet_trotzdem(self):
        """Plan nur am Fr 15.05.2026, Rest 0: Mo 11.–Fr 15.05. wäre über dem Rest, verschwindet aber, weil ein Tag belegt ist; die freien bleiben
        als „ueber_rest“, rang lückenlos."""
        self.db.tag_setzen(date(2026, 5, 15), 0, 0, "gleittag", "")
        r = self.je_tage(2026, date(2026, 5, 1), rest=0)
        self.assertNotIn(("2026-05-11", "2026-05-15"), r)
        self.assertEqual({v["status"] for v in r.values()}, {"ueber_rest"})
        self.assertEqual(sorted(v["rang"] for v in r.values()), list(range(len(r))))

    def test_vorbei_ausgeblendet_auch_eingetragen(self):
        """Ein eingetragener Brückentag vor heute erscheint nicht (vorbei)."""
        self.db.tag_setzen(date(2026, 5, 15), 0, 0, "urlaub", "")
        self.assertFalse([v for v in bericht.brueckentage(self.db, 2026, date(2026, 5, 16)) if v["urlaub"][0] <= "2026-05-15"])


class BrueckentageGeschenkt(unittest.TestCase):
    """Geschenkte Tage je Vorschlag (Entscheidung des Entwicklers 13.12.2026): benannte freie Tage im freien Block, die auf einen Soll-Tag der
    Person fallen, also das, was der Feiertag gegenüber denselben Urlaubstagen in einer normalen Woche dazugibt. Felder geschenkt (Zahl),
    geschenkt_text (Zeile der Karte) und beste (je Feiertag nur der beste Vorschlag oben). Sterne nach geschenkten Tagen je Urlaubstag.
    Kalender von Hand wie in Brueckentage; 2027: Karfreitag 26.03., Ostermontag 29.03., Allerheiligen Mo 01.11., 1.11.2026 ist ein Sonntag."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def je_tage(self, j, heute):
        """Vorschläge als {(erster, letzter Urlaubstag): Vorschlag}."""
        return {(v["urlaub"][0], v["urlaub"][-1]): v for v in bericht.brueckentage(self.db, j, heute)}

    def teilzeit_mo_do(self):
        """Teilzeit Mo–Do 2025 bis 2028 (freitags kein Soll)."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 1, 1), date(2028, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))

    def test_einzelner_tag_mit_datum(self):
        """Fr 07.05.2027 nach Christi Himmelfahrt: 1 geschenkt, Text mit Datum und Namen, drei Sterne."""
        v = self.je_tage(2027, date(2026, 11, 26))["2027-05-07", "2027-05-07"]
        self.assertEqual((v["geschenkt"], v["geschenkt_text"], v["sterne"]), (1, "+1 Tag geschenkt durch Do 06.05. (Christi Himmelfahrt)", 3))

    def test_ostern_zwei_feiertage(self):
        """Mo 22.–Do 25.03.2027: Karfreitag und Ostermontag sind Soll-Tage, 2 geschenkt für 4 Urlaubstage, zwei Sterne."""
        v = self.je_tage(2027, date(2026, 11, 26))["2027-03-22", "2027-03-25"]
        self.assertEqual((v["geschenkt"], v["geschenkt_text"], v["frei"], v["sterne"]), (2, "+2 Tage geschenkt (Karfreitag, Ostermontag)", 10, 2))

    def test_teilzeit_freier_freitag_nicht_geschenkt(self):
        """Teilzeit Mo–Do: Karfreitag fällt auf den freien Freitag und ist nicht geschenkt, nur Ostermontag; 1 für 4 ist ein Stern."""
        self.teilzeit_mo_do()
        v = self.je_tage(2027, date(2026, 11, 26))["2027-03-22", "2027-03-25"]
        self.assertEqual((v["geschenkt"], v["geschenkt_text"], v["sterne"]), (1, "+1 Tag geschenkt durch Mo 29.03. (Ostermontag)", 1))

    def test_feiertag_am_wochenende_nichts_geschenkt(self):
        """Allerheiligen So 01.11.2026 schenkt nichts: kein Vorschlag nennt ihn, jeder Vorschlag hat mindestens einen geschenkten Tag."""
        r = bericht.brueckentage(self.db, 2026, date(2026, 1, 1))
        self.assertFalse([v for v in r if "Allerheiligen" in v["geschenkt_text"]])
        self.assertTrue(all(v["geschenkt"] >= 1 for v in r))

    def test_jahreswechsel(self):
        """Mo 04.–Di 05.01.2027: Do 31.12.2026 (Silvester, frei ab Werk), Fr 01.01. und Mi 06.01. sind Soll-Tage, 3 für 2, drei Sterne, bester
        Vorschlag des Jahres (rang 0)."""
        v = self.je_tage(2027, date(2026, 11, 26))["2027-01-04", "2027-01-05"]
        self.assertEqual((v["geschenkt"], v["geschenkt_text"], v["sterne"], v["rang"]),
                         (3, "+3 Tage geschenkt (Silvester, Neujahr, Heilige Drei Könige)", 3, 0))

    def test_je_feiertag_nur_der_beste(self):
        """Teilzeit Mo–Do 2027 (Bildschirmfoto): Allerheiligen Di 02.–Do 04.11. (1 für 3) ist der beste, Mo 25.–Do 28.10. (1 für 4) nicht."""
        self.teilzeit_mo_do()
        r = self.je_tage(2027, date(2026, 11, 26))
        self.assertEqual((r["2027-11-02", "2027-11-04"]["beste"], r["2027-10-25", "2027-10-28"]["beste"]), (True, False))

    def test_beste_ohne_gemeinsamen_geschenkten_tag(self):
        """Je geschenktem Tag genau ein bester Vorschlag: die besten teilen keinen geschenkten Tag, jeder andere teilt einen mit einem besten,
        der mindestens so gut ist (rang kleiner). Ostern 2027 erscheint nur einmal."""
        r = bericht.brueckentage(self.db, 2027, date(2026, 11, 26))
        tage = {id(v): {d for d in self.geschenkte_tage(v)} for v in r}
        beste = [v for v in r if v["beste"]]
        for a in beste:
            for b in beste:
                self.assertTrue(a is b or not tage[id(a)] & tage[id(b)])
        for v in r:
            if not v["beste"]:
                self.assertTrue([b for b in beste if tage[id(b)] & tage[id(v)] and b["rang"] < v["rang"]])
        self.assertEqual(len([v for v in beste if "Ostermontag" in v["geschenkt_text"]]), 1)

    def geschenkte_tage(self, v):
        """Die Soll-Tage mit Feiertag im freien Block eines Vorschlags (von Hand: Mo–Fr und Name im Anlass)."""
        namen = bericht.tag_namen(self.db, (2026, 2027, 2028))
        von, bis = date.fromisoformat(v["von"]), date.fromisoformat(v["bis"])
        return [d for d in namen if von <= d <= bis and d.weekday() < 5]

    def test_sterne_nach_geschenkten_je_urlaubstag(self):
        """Ganzzahlig: geschenkt mindestens Urlaubstage drei Sterne, mindestens die Hälfte zwei, sonst einer."""
        self.assertEqual([ur.bruecke_sterne(u, g) for u, g in ((1, 1), (2, 3), (2, 1), (4, 2), (3, 1), (5, 2), (6, 1))], [3, 3, 2, 2, 1, 1, 1])

    def test_rang_nach_ersparnis(self):
        """rang absteigend nach geschenkten Tagen je Urlaubstag, dann längerer Block, dann weniger Urlaubstage; Sterne fallen nie mit dem Rang."""
        r = sorted(bericht.brueckentage(self.db, 2027, date(2026, 11, 26)), key=lambda v: v["rang"])
        schluessel = [(-v["geschenkt"] / v["tage"], -v["frei"], v["tage"]) for v in r]
        self.assertEqual(schluessel, sorted(schluessel))
        self.assertEqual([v["sterne"] for v in r], sorted((v["sterne"] for v in r), reverse=True))


class BrueckentageKern(unittest.TestCase):
    """ur.brueckentage mit gebauten Tagen, damit je Test nur eine Regel entscheidet. Muster je Tag ab Mo 07.01.2030: F frei, X frei mit Namen,
    W Arbeitstag (buchbar), T frei, aber Werktag (freier Teilzeit-Tag), E zählt nicht (Elternzeit ohne Stunden)."""

    START = date(2030, 1, 7)

    def kern(self, muster: str) -> list:
        """Vorschläge als (Urlaubstage, freie Tage)."""
        tage = [self.START + timedelta(days=i) for i in range(len(muster))]
        art = dict(zip(tage, muster))
        r = ur.brueckentage(tage, lambda d: {"W": True, "E": None}.get(art[d], False), {d: "Fest" for d in tage if art[d] == "X"},
                            lambda d: True, lambda d: art[d] == "T")
        return [(len(url), (bis - von).days + 1) for url, von, bis in r]

    def test_faktor_genau_2_kommt(self):
        """8 freie Tage für 4 Urlaubstage (Faktor 2,0) mit Feiertag: kommt."""
        self.assertEqual(self.kern("XWWWWFFF"), [(4, 8)])

    def test_faktor_1_8_kommt_nicht(self):
        """9 freie Tage für 5 Urlaubstage (1,8) trotz Feiertag: kommt nicht."""
        self.assertEqual(self.kern("XWWWWWFFF"), [])

    def test_sechs_urlaubstage_ja_sieben_nein(self):
        """Höchstens 6 Urlaubstage je Vorschlag (Entscheidung des Entwicklers 06.12.2026), auch wenn Faktor und Feiertag passen (14 für 6, 15 für 7)."""
        self.assertEqual(ur.BRUECKE_URLAUB_MAX, 6)
        self.assertEqual(self.kern("XXXX" + "W" * 6 + "FFFF"), [(6, 14)])
        self.assertEqual(self.kern("XXXX" + "W" * 7 + "FFFF"), [])

    def test_feiertag_in_innerer_luecke_zaehlt(self):
        """Der benannte Tag darf im freien Block zwischen zwei Teilstücken liegen."""
        self.assertIn((4, 9), self.kern("FFWWXWWFF"))

    def test_ohne_benannten_tag_nichts(self):
        """Ohne benannten freien Tag kein Vorschlag, auch bei gutem Faktor."""
        self.assertEqual(self.kern("FFFWFFF"), [])

    def test_dominiert_faellt_weg(self):
        """2 für 5 fällt weg, weil 2 für 6 mit demselben Feiertag mehr bringt; der lange Block (4 für 10) bleibt."""
        self.assertEqual(self.kern("FFWWXWWFFF"), [(2, 6), (4, 10)])

    def test_gleichstand_dominiert_nicht(self):
        """Zwei gleich gute Vorschläge (je 2 für 5, derselbe Feiertag) bleiben beide."""
        self.assertEqual(self.kern("FFWWXWWFF"), [(2, 5), (2, 5), (4, 9)])

    def test_werktag_in_luecke_trennt(self):
        """Ein freier Werktag (Teilzeit) zwischen zwei Teilstücken trennt; am Rand zählt er als frei."""
        self.assertEqual(self.kern("XWWTWWFF"), [(2, 4)])
        self.assertEqual(self.kern("TXWWFF"), [(2, 6)])

    def test_nicht_zaehlender_tag_trennt(self):
        """Ein Tag, der nicht zählt (None, Elternzeit), trennt."""
        self.assertEqual(self.kern("XWEWFF"), [])


class BrueckeTippenPlanen(MitFrischerDatenbank):
    """Ein Brückentage-Vorschlag wird gebucht wie im Blatt „Urlaub planen“ (POST /api/planung von erstem bis letztem Urlaubstag; Entscheidung des
    Entwicklers 06.12.2026): danach fehlt er in GET /api/urlaub/<J>, Erholungsurlaub zählt genau seine Urlaubstage (Wochenende und Feiertage nicht).
    Plant man denselben Zeitraum noch einmal (schon eingetragen oder schon geplant, beides sind normale Tageseinträge), kommt kein Tag doppelt
    dazu. Jahr 2040 liegt sicher nach heute (die Route rechnet ab date.today())."""

    J = 2040

    def stand(self):
        """Antwort von GET /api/urlaub/<J> über die Route."""
        return routen_urlaub.UrlaubRouten()._routen_urlaub("GET", f"/api/urlaub/{self.J}", self.db, False)

    def planen(self, art, von, bis):
        """Wie POST /api/planung: Vorschau rechnen und ihre neuen Tage eintragen. Rückgabe: die Vorschau."""
        v = planung.vorschau(self.db, art, von, bis, heute=date(self.J, 1, 1))
        routen_zeiten.planen(self.db, art, v)
        return v

    def vorschlag_ueber_wochenende(self, liste):
        """Erster Vorschlag mit mehreren Urlaubstagen, zwischen deren erstem und letztem ein Wochenende oder Feiertag liegt."""
        return next(v for v in liste if (date.fromisoformat(v["urlaub"][-1]) - date.fromisoformat(v["urlaub"][0])).days + 1 > v["tage"])

    def test_vorschlag_planen_verschwindet_und_zaehlt_seine_tage(self):
        """Vorschlag über ein Wochenende oder einen Feiertag geplant: genau seine Urlaubstage neu, er fehlt danach, Rest sinkt um seine Tage."""
        vorher = self.stand()
        v = self.vorschlag_ueber_wochenende(vorher["brueckentage"])
        p = self.planen("urlaub", date.fromisoformat(v["urlaub"][0]), date.fromisoformat(v["urlaub"][-1]))
        self.assertEqual(p["neu"], v["urlaub"])
        nachher = self.stand()
        self.assertFalse([x for x in nachher["brueckentage"] if set(x["urlaub"]) & set(v["urlaub"])])
        self.assertEqual(nachher["rest"], vorher["rest"] - v["tage"])

    def test_nochmal_planen_zaehlt_nichts_doppelt(self):
        """Derselbe Zeitraum ein zweites Mal (Blatt aus einem alten Stand): neu leer, alle Tage „schon“, der Rest sinkt nicht weiter."""
        v = self.vorschlag_ueber_wochenende(self.stand()["brueckentage"])
        von, bis = date.fromisoformat(v["urlaub"][0]), date.fromisoformat(v["urlaub"][-1])
        self.planen("urlaub", von, bis)
        rest = self.stand()["rest"]
        p = self.planen("urlaub", von, bis)
        self.assertEqual((p["neu"], p["schon"], p["uebersprungen"]), ([], v["tage"], []))
        self.assertEqual(self.stand()["rest"], rest)

    def test_teils_andere_art_wird_uebersprungen_mit_grund(self):
        """Ein Tag im Zeitraum ist schon als Gleittag geplant: Urlaub plant nur die übrigen, der Gleittag steht mit Grund in „übersprungen“."""
        v = self.vorschlag_ueber_wochenende(self.stand()["brueckentage"])
        erster = date.fromisoformat(v["urlaub"][0])
        self.planen("gleittag", erster, erster)
        p = self.planen("urlaub", erster, date.fromisoformat(v["urlaub"][-1]))
        self.assertEqual(p["neu"], v["urlaub"][1:])
        self.assertEqual(p["uebersprungen"], [{"datum": v["urlaub"][0], "grund": "schon eingetragen: Gleittag"}])
        self.assertEqual(self.stand()["gleittage"], 1)


class KindKrankVorgaben(MitFrischerDatenbank):
    """Fehler Kind krank (Entscheidung des Entwicklers vom 24.11.2026): GET /api/urlaub/<J> nennt die Tage je Vorgabe für das Jahr, damit die
    Oberfläche beim Wechsel der Vorgabe Zahl und Satz nachziehen kann. Grenzfälle: letztes Jahr mit befristeter Regel (2026) und Folgejahr (2027)."""

    def stand(self, j):
        """Antwort von GET /api/urlaub/<j> über die Route."""
        return routen_urlaub.UrlaubRouten()._routen_urlaub("GET", f"/api/urlaub/{j}", self.db, False)

    def test_tage_je_vorgabe_im_jahr(self):
        self.assertEqual(konfig.kind_krank_vorgaben(2026), {"gesetzlich": 15, "beamte_by": 12})
        self.assertEqual(konfig.kind_krank_vorgaben(2027), {"gesetzlich": 10, "beamte_by": 8})
        self.assertEqual(konfig.kind_krank_vorgaben(2024), {"gesetzlich": 15, "beamte_by": 12})   # Schaltjahr, erstes Jahr der Regel
        self.assertEqual(self.stand(2026)["kind_krank_vorgaben"], {"gesetzlich": 15, "beamte_by": 12})
        self.assertEqual(self.stand(2027)["kind_krank_vorgaben"], {"gesetzlich": 10, "beamte_by": 8})

    def test_folgejahr_speichern_laesst_laufendes_jahr(self):
        """Einstellungen › Arbeitszeit speichert im Folgejahr ab 1.1. für alle späteren Versionen (ab_datum_folgend); das laufende Jahr bleibt."""
        konfig.aendern({"kind_krank_dienst": "beamte_by"}, "ab_datum_folgend", "2027-01-01")
        jetzt, folge = self.stand(2026), self.stand(2027)
        self.assertEqual((jetzt["kind_krank_dienst"], jetzt["kind_krank_max"]), ("gesetzlich", 15))
        self.assertEqual((folge["kind_krank_dienst"], folge["kind_krank_max"]), ("beamte_by", 8))


if __name__ == "__main__":
    unittest.main()
