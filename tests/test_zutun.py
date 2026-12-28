# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Karte „Zu tun“ (zutun.py): Einträge je Lage, Stufen, abgeschaltete Module und Grenzfälle (Jahreswechsel, Schaltjahr, Feiertag,
Teilzeit- und Elternzeit-Abschnitt, leere Datenbank, Mitternacht). Feste Tage für die Teile mit eigenem Datum; Quote und Saldo
rechnen im Rechenkern mit dem echten heute und werden deshalb relativ zu date.today() geprüft."""
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import konfig
from kern import urlaub, woche
from kern import zutun
from tests.vorlage import SERVER_TAKT, frisch, standard_db
from kern.regeln import Abschnitt


def ids(eintraege):
    """Nur die Kennungen der Einträge, in ihrer Reihenfolge."""
    return [e["id"] for e in eintraege]


def arbeit(db, von: date, bis: date, ho=0, dst=480):
    """Trägt an jedem Werktag von bis bis einen Arbeitstag ein (auch Feiertage, das stört die Prüfung nicht)."""
    db.tage_setzen([(d, ho, dst, "", "") for d in (von + timedelta(days=n) for n in range((bis - von).days + 1)) if d.weekday() < 5])   # eine Transaktion statt je Tag eine (fsync)


def heute_fest(test, heute: date):
    """„Heute“ des Rechenkerns fest bis zum Ende des Tests: ohne Eintrag beginnt das Gleitzeit-Konto heute (woche._ohne_beginn), sonst
    zählte die leere Datenbank das Soll vom echten heute bis zum festen Tag des Tests."""
    test.enterContext(mock.patch.object(woche, "date", type("HeuteFest", (date,), {"today": classmethod(lambda c: heute)})))


class Grundlagen(unittest.TestCase):
    """Prüft die Grundlagen der Zu-tun-Liste: leere Datenbank, Modul aus, Form und Reihenfolge."""
    def setUp(self):
        """Heute des Rechenkerns = Tag der Tests."""
        heute_fest(self, date(2031, 6, 18))

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_leere_datenbank_ohne_stand_meldet_nichts(self):
        self.assertEqual(zutun.eintraege(frisch(), date(2031, 6, 18), {}), [])

    def test_leere_datenbank_meldet_keine_fehlende_sicherung(self):
        self.assertEqual(zutun.eintraege(frisch(), date(2031, 6, 18), {"letzte_sicherung": "", "plattform": "browser"}), [])

    def test_modul_zutun_aus_ergibt_leere_liste(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        konfig.aendern({"module_aus": ["zutun"]}, "rueckwirkend")
        self.assertEqual(zutun.eintraege(db, date(2031, 6, 18), {"letzte_sicherung": ""}), [])

    def test_form_und_reihenfolge(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        stand = {"letzte_sicherung": "", "admin": {"passwort_offen": 2, "papierkorb": 0},
                 "ziel": {"eingerichtet": True}, "passwort": True, "konflikte": [{}], "letzter": {"ok": True, "zeit": "2031-06-17T10:00:00"}}
        r = zutun.eintraege(db, date(2031, 6, 18), stand)
        self.assertEqual([e["stufe"] for e in r], sorted((e["stufe"] for e in r), key=["rot", "gelb", "info"].index))
        self.assertIn("abgleich-konflikte", ids(r))
        self.assertNotIn("sicherung-nie", ids(r))                    # mit Synchronisierung warnt der Sync, nicht die Sicherung (funktionen.md 9)
        self.assertIn("admin-passwort-offen", ids(r))
        self.assertNotIn("admin-papierkorb", ids(r))                 # 0 = nichts zu tun
        for e in r:
            self.assertEqual(set(e) - {"fehlend"}, {"id", "stufe", "text", "knopf", "ziel"})                  # „fehlend“ nur bei tage-fehlen mit mehreren Tagen
            self.assertTrue(e["ziel"].startswith("#/"))


class Sicherung(unittest.TestCase):
    """Prüft den Zu-tun-Hinweis zur fehlenden oder alten Sicherung mit seinen Stufen und Grenzen."""
    def setUp(self):
        """Legt eine frische Testdatenbank mit einem Bürotag am 02.06.2031 an."""
        self.db = frisch()
        self.db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _ids(self, letzte, plattform="server", heute=date(2031, 6, 18)):
        """Liefert die Kennungen der Zu-tun-Einträge für Stand der letzten Sicherung und Plattform."""
        return ids(zutun.eintraege(self.db, heute, {"letzte_sicherung": letzte, "plattform": plattform}))

    def _stufe(self, kennung, letzte, plattform="server", heute=date(2031, 6, 18)):
        """Stufe des Eintrags mit der Kennung oder None, wenn er fehlt."""
        r = zutun.eintraege(self.db, heute, {"letzte_sicherung": letzte, "plattform": plattform})
        return next((e["stufe"] for e in r if e["id"] == kennung), None)

    def test_nie_gesichert_gelb_ab_60_rot_ab_180_tagen(self):
        """Erster Eintrag 02.06.2031: Alter 59, 60, 179, 180 Tage."""
        for heute, erwartet in ((date(2031, 7, 31), None), (date(2031, 8, 1), "gelb"), (date(2031, 11, 28), "gelb"), (date(2031, 11, 29), "rot")):
            self.assertEqual(self._stufe("sicherung-nie", "", "browser", heute), erwartet, heute)

    def test_alt_gelb_ab_60_rot_ab_180_tagen(self):
        for letzte, erwartet in (("2031-04-20", None), ("2031-04-19", "gelb"), ("2030-12-21", "gelb"), ("2030-12-20", "rot")):    # 59, 60, 179, 180 Tage
            for plattform in ("browser", "android", "desktop", "server"):
                self.assertEqual(self._stufe("sicherung-alt", letzte, plattform), erwartet, (letzte, plattform))

    def test_vorgabe_aus_dem_kern(self):
        self.assertEqual((konfig.SICHERUNG_TAGE, konfig.SICHERUNG_ROT_TAGE), (60, 180))
        self.assertEqual(konfig.STANDARD["zutun_sicherung_tage"], 0)

    def test_mit_sync_kein_hinweis(self):
        stand = {"letzte_sicherung": "", "ziel": {"eingerichtet": True, "art": "ordner"}, "passwort": True}
        for letzte in ("", "2031-01-01"):
            r = ids(zutun.eintraege(self.db, date(2031, 12, 18), {**stand, "letzte_sicherung": letzte}))
            self.assertFalse([i for i in r if i.startswith("sicherung")], letzte)

    def test_mit_github_kein_hinweis(self):
        for letzte in ("", "2030-01-01"):
            r = ids(zutun.eintraege(self.db, date(2031, 12, 18), {"letzte_sicherung": letzte, "github": {"repo": "a/b"}}))
            self.assertFalse([i for i in r if i.startswith("sicherung")], letzte)

    def test_ohne_angabe_nichts(self):
        self.assertFalse([i for i in ids(zutun.eintraege(self.db, date(2031, 6, 18), {})) if i.startswith("sicherung")])

    def test_zeitangabe_und_unbekannte_plattform(self):
        self.assertEqual(self._stufe("sicherung-alt", "2031-04-19T23:59:00", "browser"), "gelb")
        self.assertIsNone(self._stufe("sicherung-alt", "2031-06-10", "ios"))               # Plattform der entfernten iOS-Hülle: kein Absturz

    def test_eigene_grenze_70_gibt_gelb_70_rot_210(self):
        konfig.aendern({"zutun_sicherung_tage": 70}, "rueckwirkend")
        for letzte, erwartet in (("2031-04-10", None), ("2031-04-09", "gelb"), ("2030-11-21", "gelb"), ("2030-11-20", "rot")):      # 69, 70, 209, 210 Tage
            self.assertEqual(self._stufe("sicherung-alt", letzte), erwartet, letzte)

    def test_kleine_eigene_grenze_rot_nie_vor_180(self):
        konfig.aendern({"zutun_sicherung_tage": 14}, "rueckwirkend")       # gespeicherte alte Gelb-Grenze bleibt wirksam
        self.assertEqual(self._stufe("sicherung-alt", "2031-06-04"), "gelb")       # 14 Tage
        self.assertEqual(self._stufe("sicherung-alt", "2031-06-05"), None)         # 13 Tage
        self.assertEqual(self._stufe("sicherung-alt", "2030-12-21"), "gelb")       # 179 Tage
        self.assertEqual(self._stufe("sicherung-alt", "2030-12-20"), "rot")        # 180 Tage

    def test_null_ist_die_vorgabe(self):
        konfig.aendern({"zutun_sicherung_tage": 0}, "rueckwirkend")
        self.assertEqual(self._stufe("sicherung-alt", "2031-04-20"), None)
        self.assertEqual(self._stufe("sicherung-alt", "2031-04-19"), "gelb")
        self.assertEqual(self._stufe("sicherung-alt", "2030-12-20"), "rot")

    def test_jahreswechsel_und_schaltjahr(self):
        self.assertEqual(self._stufe("sicherung-alt", "2031-11-02", "browser", date(2032, 1, 1)), "gelb")    # 60 Tage über Silvester
        self.assertIsNone(self._stufe("sicherung-alt", "2031-11-03", "browser", date(2032, 1, 1)))          # 59
        self.assertEqual(self._stufe("sicherung-alt", "2031-07-05", "browser", date(2032, 1, 1)), "rot")    # 180
        self.assertEqual(self._stufe("sicherung-alt", "2031-12-31", "browser", date(2032, 2, 29)), "gelb")  # 60 mit dem 29.02.
        self.assertIsNone(self._stufe("sicherung-alt", "2032-01-01", "browser", date(2032, 2, 29)))         # 59
        self.assertEqual(self._stufe("sicherung-alt", "2031-09-02", "browser", date(2032, 2, 29)), "rot")   # 180

    def test_text_mit_deutschem_datum(self):
        e = next(e for e in zutun.eintraege(self.db, date(2031, 6, 18), {"letzte_sicherung": "2030-12-01"}) if e["id"] == "sicherung-alt")
        self.assertIn("01.12.2030", e["text"])
        self.assertEqual(e["stufe"], "rot")

    def test_kaputtes_datum_zaehlt_wie_keine_angabe(self):
        self.assertNotIn("sicherung-alt", self._ids("gestern"))

    def test_modul_aus(self):
        konfig.aendern({"module_aus": ["sicherung"]}, "rueckwirkend")
        self.assertFalse([i for i in self._ids("") if i.startswith("sicherung")])

    def test_regeln_pruefen(self):
        for k, v in (("zutun_sicherung_tage", -1), ("zutun_sicherung_tage", 366), ("zutun_saldo_grenze", -1), ("zutun_saldo_grenze", 1000), ("zutun_saldo_grenze", "x")):
            with self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen({k: v})
        self.assertEqual(konfig.pruefen({"zutun_sicherung_tage": "0", "zutun_saldo_grenze": 40}), {"zutun_sicherung_tage": 0, "zutun_saldo_grenze": 40})
        for v in (-1, 1000, "x"):
            with self.subTest(zutun_saldo_minus=v), self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen({"zutun_saldo_minus": v})
        self.assertEqual(konfig.pruefen({"zutun_saldo_minus": 0, "zutun_saldo_grenze": 0}), {"zutun_saldo_minus": 0, "zutun_saldo_grenze": 0})   # 0 = kein Hinweis
        self.assertEqual((konfig.STANDARD["zutun_saldo_grenze"], konfig.STANDARD["zutun_saldo_minus"]), (40, 40))
        self.assertIn("zutun", konfig.MODULE)


class Sync(unittest.TestCase):
    """Prüft die Zu-tun-Hinweise zur Synchronisierung: Passwort, Einrichtung, Anmeldung, Fehler, Konflikte und Alter."""
    HEUTE = date(2031, 6, 18)

    def setUp(self):
        """Legt eine frische Testdatenbank an, heute des Rechenkerns = HEUTE."""
        self.db = frisch()
        heute_fest(self, self.HEUTE)

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _r(self, **stand):
        """Liefert die Zu-tun-Einträge für eine eingerichtete Synchronisierung mit Passwort, einzelne Angaben überschreibbar."""
        return zutun.eintraege(self.db, self.HEUTE, {"ziel": {"eingerichtet": True}, "passwort": True, **stand})

    def test_alles_gut(self):
        self.assertEqual(self._r(letzter={"ok": True, "zeit": "2031-06-17T08:00:00"}, konflikte=[]), [])

    def test_passwort_fehlt(self):
        e = self._r(passwort=False)
        self.assertEqual([(x["id"], x["stufe"]) for x in e], [("abgleich-passwort", "rot")])

    def test_nicht_eingerichtet_nichts(self):
        self.assertEqual(zutun.eintraege(self.db, self.HEUTE, {"ziel": {"eingerichtet": False}, "passwort": False, "github": None}), [])

    def test_github_zaehlt_als_eingerichtet(self):
        self.assertIn("abgleich-passwort", ids(zutun.eintraege(self.db, self.HEUTE, {"ziel": {"eingerichtet": False}, "github": {"repo": "a/b"}, "passwort": False})))

    def test_anmeldung_je_grund_eigener_text(self):
        texte = set()
        for grund in ("anmeldung", "geraet-ungueltig", "gesperrt", "zertifikat"):
            e = self._r(server_anmeldung={"angemeldet": False, "fehler": grund})
            self.assertEqual([(x["id"], x["stufe"]) for x in e], [("abgleich-anmeldung", "rot")])
            texte.add(e[0]["text"])
        self.assertEqual(len(texte), 4)
        self.assertEqual(self._r(server_anmeldung={"angemeldet": True, "fehler": ""}), [])

    def test_fehler_und_konflikte(self):
        e = self._r(letzter={"ok": False, "zeit": "2031-06-17T08:00:00", "fehler": "intern"}, konflikte=[{}, {}, {}])
        self.assertEqual(ids(e), ["abgleich-fehler", "abgleich-konflikte"])
        self.assertNotIn("intern", e[0]["text"])                      # keine internen Angaben in der Karte
        self.assertIn("3", e[1]["text"])

    def test_alt_ab_sieben_tagen_auch_ueber_silvester(self):
        self.assertNotIn("abgleich-alt", ids(self._r(letzter={"ok": True, "zeit": "2031-06-12T08:00:00"})))
        self.assertIn("abgleich-alt", ids(self._r(letzter={"ok": True, "zeit": "2031-06-11T08:00:00"})))
        heute_fest(self, date(2032, 1, 3))
        e = zutun.eintraege(self.db, date(2032, 1, 3), {"ziel": {"eingerichtet": True}, "passwort": True, "letzter": {"ok": True, "zeit": "2031-12-27T23:00:00"}})
        self.assertEqual(ids(e), ["abgleich-alt"])

    def test_geraet_hinkt_ueber_sieben_tage(self):
        """Stand der Geräte (16.12.2026): Hinkt ein anderes Gerät mehr als SYNC_ALT_TAGE hinterher, ein gelber Eintrag; abgemeldete zählen nicht."""
        def geraet(seit, **mehr):
            """Ein anderes Gerät aus andere_geraete mit hinkt_seit."""
            return {"name": "abgleich-aaaaaaaaaaaaaaaa.zsich", "kurz": "aaaaaa", "hinkt_seit": seit, "abgemeldet": False, **mehr}
        self.assertNotIn("abgleich-geraet-alt", ids(self._r(andere_geraete=[geraet("2031-06-11T08:00:00")])))
        e = [x for x in self._r(andere_geraete=[geraet("2031-06-10T23:00:00"), geraet("")]) if x["id"] == "abgleich-geraet-alt"]
        self.assertEqual([(x["stufe"], x["ziel"]) for x in e], [("gelb", "#/sync")])
        self.assertIn("10.06.2031", e[0]["text"])
        self.assertNotIn("abgleich-geraet-alt", ids(self._r(andere_geraete=[geraet("2031-06-01T08:00:00", abgemeldet=True)])))
        self.assertNotIn("abgleich-geraet-alt", ids(self._r(andere_geraete=[{"name": "kaputt"}])))   # Werte von außen: fehlende Felder melden nichts

    def test_modul_aus_oder_sync_aus(self):
        self.assertEqual(self._r(passwort=False, modul_aus=True), [])
        konfig.aendern({"module_aus": ["abgleich"]}, "rueckwirkend")
        self.assertEqual(self._r(passwort=False, konflikte=[{}]), [])
    def test_netz_frage_auch_ohne_eingerichteten_sync(self):
        """Nach dem Update ist kein Netz bestätigt: Die Freigaben bleiben zu, bis die Person das Netz bestätigt. Die Frage steht auf der Sync-Karte,
        „Zu tun“ weist darauf hin, auch wenn nur die Oberfläche (8794) freigegeben ist und kein Sync eingerichtet."""
        e = zutun.eintraege(self.db, self.HEUTE, {"ziel": {"eingerichtet": False}, "netz_frage": True})
        self.assertEqual([(x["id"], x["stufe"], x["ziel"], x["text"]) for x in e], [("netz-bestaetigen", "gelb", "#/sync", zutun.NETZ_FRAGE_TEXT)])
        self.assertNotIn("netz-bestaetigen", ids(self._r()))
        self.assertEqual(self._r(netz_frage=True, modul_aus=True), [])


class TageFehlen(unittest.TestCase):
    """Prüft den Hinweis auf fehlende Tage, auch über Jahreswechsel, Schaltjahr, Teilzeit, Feiertage und Wochenende."""
    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _fehlen(self, db, heute):
        """Liefert den Eintrag „tage-fehlen“ oder None."""
        return next((e for e in zutun.eintraege(db, heute, {}) if e["id"] == "tage-fehlen"), None)

    def test_luecke_mit_text_und_ziel(self):
        db = frisch()
        arbeit(db, date(2031, 6, 3), date(2031, 6, 6))           # Di bis Fr (Mo 02.06. ist Pfingstmontag), danach nichts mehr
        self.assertEqual(zutun.fehlende_tage(db, date(2031, 6, 12)), [date(2031, 6, 9), date(2031, 6, 10), date(2031, 6, 11)])   # heute zählt nicht
        e = self._fehlen(db, date(2031, 6, 12))
        self.assertEqual(e["stufe"], "gelb")
        self.assertEqual(e["text"], "2 Arbeitstage ohne Eintrag (seit 09.06.)")      # den 11.06. meldet stempel-vergessen (funktionen.md 2b)
        self.assertEqual(e["ziel"], "#/tag/2031-06-09/bearbeiten")
        self.assertEqual(e["fehlend"], ["2031-06-09", "2031-06-10"])                # dieselben Tage wie die Zahl im Text, je ein Sprung zum Tag

    def test_liste_nur_bei_mehreren_tagen(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 16), 0, 480, "", "")
        e = self._fehlen(db, date(2031, 6, 19))                                   # 17.06. fehlt, 18.06. meldet stempel-vergessen
        self.assertEqual(e["text"], "1 Arbeitstag ohne Eintrag (seit 17.06.)")
        self.assertNotIn("fehlend", e)

    def test_liste_ueber_jahreswechsel_teilzeit_und_ab(self):
        """Liste über den Jahreswechsel (24./25./26./31.12., 01.01. und 06.01. frei), Teilzeit Mo/Di ab 05.01. und „Erfassung gültig ab“ am 22.12."""
        db = frisch()
        db.tag_setzen(date(2031, 12, 15), 0, 480, "", "")
        self._ab(db, date(2031, 12, 22))
        db.abschnitt_speichern(Abschnitt(date(2032, 1, 5), date(2032, 1, 31), 16.0, "teilzeit", "Mo,Di"))
        e = self._fehlen(db, date(2032, 1, 14))
        self.assertEqual(e["fehlend"], ["2031-12-22", "2031-12-23", "2031-12-29", "2031-12-30", "2032-01-02", "2032-01-05", "2032-01-12"])
        self.assertEqual(e["text"], "7 Arbeitstage ohne Eintrag (seit 22.12.)")   # Di 13.01. meldet stempel-vergessen

    def test_feiertag_wochenende_und_heute_zaehlen_nicht(self):
        db = frisch()
        arbeit(db, date(2031, 4, 28), date(2031, 4, 30))
        self.assertEqual(zutun.fehlende_tage(db, date(2031, 5, 2)), [])          # 1. Mai ist Feiertag, heute (2.) zählt nicht

    def test_urlaub_und_krank_zaehlen_als_eingetragen_notiz_allein_nicht(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        db.tag_setzen(date(2031, 6, 3), 0, 0, "urlaub", "")
        db.tag_setzen(date(2031, 6, 4), 0, 0, "krank", "")
        db.tag_setzen(date(2031, 6, 5), 0, 0, "", "nur eine Notiz")
        self.assertEqual(zutun.fehlende_tage(db, date(2031, 6, 6)), [date(2031, 6, 5)])

    def test_hoechstens_31_tage_zurueck_und_nicht_vor_dem_ersten_eintrag(self):
        db = frisch()
        db.tag_setzen(date(2031, 1, 6), 0, 480, "", "")
        fehlen = zutun.fehlende_tage(db, date(2031, 6, 18))
        self.assertEqual(min(fehlen), date(2031, 5, 19))                        # heute minus 31 Tage = Sa 18.05., erster Arbeitstag Mo 19.05.
        db2 = frisch()
        db2.tag_setzen(date(2031, 6, 16), 0, 480, "", "")
        self.assertEqual(zutun.fehlende_tage(db2, date(2031, 6, 18)), [date(2031, 6, 17)])

    def test_jahreswechsel_mit_eigenem_freien_tag_je_jahr(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 22), 0, 480, "", "")
        db.jahr_setzen(2031, 30, [date(2031, 12, 29)])
        db.jahr_setzen(2032, 30, [date(2032, 1, 2)])
        # 23.12. Di, 24./25./26. frei, 29. eigener freier Tag, 30. Di, 31. frei, 1.1. Feiertag, 2.1. eigener freier Tag
        self.assertEqual(zutun.fehlende_tage(db, date(2032, 1, 5)), [date(2031, 12, 23), date(2031, 12, 30)])

    def test_schaltjahr(self):
        db = frisch()
        db.tag_setzen(date(2032, 2, 27), 0, 480, "", "")
        self.assertEqual(zutun.fehlende_tage(db, date(2032, 3, 2)), [date(2032, 3, 1)])          # 28./29.02.2032 sind Sa/So
        db2 = frisch()
        db2.tag_setzen(date(2028, 2, 28), 0, 480, "", "")
        self.assertEqual(zutun.fehlende_tage(db2, date(2028, 3, 1)), [date(2028, 2, 29)])        # 29.02.2028 ist ein Dienstag

    def test_teilzeit_und_elternzeit_abschnitt(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        db.abschnitt_speichern(Abschnitt(date(2031, 6, 3), date(2031, 6, 8), 20.0, "teilzeit", "Mo,Di"))
        db.abschnitt_speichern(Abschnitt(date(2031, 6, 9), date(2031, 6, 13), 0.0, "elternzeit", ""))
        self.assertEqual(zutun.fehlende_tage(db, date(2031, 6, 17)), [date(2031, 6, 3), date(2031, 6, 16)])

    def _ab(self, db, ab: date):
        """Startwerte mit „Erfassung gültig ab“ (R6), alle Zahlen 0."""
        db.startwerte_setzen({**{f: 0 for f in konfig.STARTWERTE_NAMEN}, "ab": ab.isoformat()}, sichern=False)

    def test_luecken_erst_ab_datum(self):
        """M1: erster Eintrag Mo 02.06.2025 (vor ab), ab Mo 16.06.2025, heute Mi 18.06.: fehlend nur 16. und 17.06., nicht 03.–13.06."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self._ab(db, date(2025, 6, 16))
        self.assertEqual(zutun.fehlende_tage(db, date(2025, 6, 18)), [date(2025, 6, 16), date(2025, 6, 17)])

    def test_luecken_ab_datum_ueber_jahreswechsel(self):
        """M1 Jahreswechsel: erster Eintrag Mo 15.12.2031, ab Fr 02.01.2032, heute Mi 07.01.2032 (Bayern): 02. und 05.01.;
        Di 06.01. ist Heilige Drei Könige, die Tage im Dezember liegen vor ab."""
        db = frisch()
        db.tag_setzen(date(2031, 12, 15), 0, 480, "", "")
        self._ab(db, date(2032, 1, 2))
        self.assertEqual(zutun.fehlende_tage(db, date(2032, 1, 7)), [date(2032, 1, 2), date(2032, 1, 5)])

    def test_tage_unter_der_laufenden_uhr_fehlen_nicht(self):
        """Die Uhr läuft seit Mo 30.11.2026, 08:00: Die Zeit steht in der Uhr, Nachtragen lehnt das Speichern ab. Es bleibt nur stempel-offen."""
        db = frisch()
        arbeit(db, date(2026, 11, 2), date(2026, 11, 27))
        db.stempel_setzen("dst", datetime(2026, 11, 30, 8, 0))
        kennungen = ids(zutun.eintraege(db, datetime(2026, 12, 1, 10, 0), {}))
        self.assertIn("stempel-offen", kennungen)
        self.assertNotIn("tage-fehlen", kennungen)
        self.assertNotIn("stempel-vergessen", kennungen)
        self.assertEqual(zutun.fehlende_tage(db, date(2026, 12, 3)), [])         # auch die Tage nach dem Beginn liegen unter der Uhr

    def test_tage_vor_der_laufenden_uhr_fehlen_weiter(self):
        """Uhr seit Fr 02.01.2032 (über den Jahreswechsel): Di 30.12. davor fehlt weiter, der 02.01. nicht; eine Uhr von heute ändert nichts."""
        db = frisch()
        arbeit(db, date(2031, 12, 22), date(2031, 12, 29))
        db.stempel_setzen("ho", datetime(2032, 1, 2, 8, 0))
        self.assertEqual(self._fehlen(db, datetime(2032, 1, 5, 9, 0))["text"], "1 Arbeitstag ohne Eintrag (seit 30.12.)")
        db.stempel_setzen("ho", datetime(2032, 1, 5, 8, 0))
        self.assertEqual(zutun.fehlende_tage(db, date(2032, 1, 5)), [date(2031, 12, 30), date(2032, 1, 2)])

    def test_uhr_ohne_modul_stempel_verschweigt_keinen_tag(self):
        """Modul Stempeluhr aus: Die Uhr ist nirgends zu sehen, kein anderer Hinweis nennt den Tag, also meldet ihn tage-fehlen weiter."""
        db = frisch()
        arbeit(db, date(2026, 11, 2), date(2026, 11, 27))
        db.stempel_setzen("dst", datetime(2026, 11, 30, 8, 0))
        konfig.aendern({"module_aus": ["stempel"]}, "rueckwirkend")
        self.assertEqual(self._fehlen(db, datetime(2026, 12, 1, 10, 0))["text"], "1 Arbeitstag ohne Eintrag (seit 30.11.)")

    def test_modul_monat_aus(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        konfig.aendern({"module_aus": ["monat"]}, "rueckwirkend")
        self.assertIsNone(self._fehlen(db, date(2031, 6, 10)))


class Stempel(unittest.TestCase):
    """Prüft den Hinweis auf eine offene Stempeluhr: länger als die eingestellte Dauer, seit gestern und über Silvester."""
    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _offen(self, heute):
        """Liefert die Einträge „stempel-offen“."""
        return [e for e in zutun.eintraege(self.db, heute, {}) if e["id"] == "stempel-offen"]

    def test_laeuft_laenger_als_die_dauer(self):
        """Ab der Dauer „Gehen vergessen nach“ (ab Werk 09:55, seit 24.12.2026; vorher fest 10 Stunden)."""
        self.db.stempel_setzen("ho", datetime(2031, 6, 18, 7, 30))
        self.assertEqual(self._offen(datetime(2031, 6, 18, 17, 25)), [])
        e = self._offen(datetime(2031, 6, 18, 17, 26))
        self.assertEqual((e[0]["stufe"], e[0]["knopf"], e[0]["ziel"]), ("rot", "Gehen nachtragen", "#/start/stempel"))
        self.assertEqual(e[0]["text"], "Die Stempeluhr läuft seit 18.06., 07:30 Uhr: Gehen nachtragen.")

    def test_seit_gestern_auch_unter_zehn_stunden(self):
        self.db.stempel_setzen("dst", datetime(2031, 6, 17, 22, 0))
        self.assertTrue(self._offen(datetime(2031, 6, 18, 1, 0)))               # Spätdienst über Mitternacht: ab 00:00 (funktionen.md 2b)
        self.db.stempel_loeschen()
        self.db.stempel_setzen("dst", datetime(2031, 6, 18, 0, 5))
        self.assertEqual(self._offen(datetime(2031, 6, 18, 9, 0)), [])

    def test_nur_datum_tag_vor_heute(self):
        self.db.stempel_setzen("ho", datetime(2031, 6, 17, 8, 0))
        self.assertTrue(self._offen(date(2031, 6, 18)))
        self.db.stempel_loeschen()
        self.db.stempel_setzen("ho", datetime(2031, 6, 18, 0, 5))
        self.assertEqual(self._offen(date(2031, 6, 18)), [])

    def test_silvester(self):
        self.db.stempel_setzen("ho", datetime(2031, 12, 31, 8, 0))
        self.assertIn("31.12.", self._offen(datetime(2032, 1, 1, 9, 0))[0]["text"])

    def test_modul_aus(self):
        self.db.stempel_setzen("ho", datetime(2031, 6, 17, 8, 0))
        konfig.aendern({"module_aus": ["stempel"]}, "rueckwirkend")
        self.assertEqual(self._offen(date(2031, 6, 18)), [])


class StempelMitternachtHinweis(unittest.TestCase):
    """Einmaliger Hinweis nach dem Update (Entscheidung des Entwicklers vom 24.11.2026): Die Stempeluhr endet ab Werk um 23:59. Stufe info, also mit
    „Nicht mehr zeigen“ in der Oberfläche; nur mit Modul Stempeluhr, nur wenn schon eine Uhr über Mitternacht lief (Gehen nach 24:00; sonst ändert sich für die Person nichts) und nur, solange die Regel aus ist."""

    def setUp(self):
        """Legt eine frische Testdatenbank an und setzt die Einstellungen zurück."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def hinweis(self):
        """Der Eintrag „stempel-mitternacht“ am 18.06.2031 (Liste mit höchstens einem Eintrag)."""
        return [e for e in zutun.eintraege(self.db, date(2031, 6, 18), {}) if e["id"] == "stempel-mitternacht"]

    def test_nur_wer_ueber_mitternacht_gestempelt_hat(self):
        self.db.tag_setzen(date(2031, 6, 16), 480, 0, "", "", kommen=480, gehen=990, pause=30)
        self.assertEqual(self.hinweis(), [])                                    # neue Regel ändert für diese Person nichts
        self.db.tag_setzen(date(2031, 6, 16), 480, 0, "", "", kommen=1200, gehen=1710, pause=30)
        self.assertEqual(self.hinweis(), [{"id": "stempel-mitternacht", "stufe": "info", "text": "Die Stempeluhr endet jetzt spätestens um 23:59. Einstellen unter Arbeitszeit.",
                                           "knopf": "Einstellen", "ziel": "#/einstellungen/arbeitszeit"}])

    def test_grenze_gehen_genau_24_uhr(self):
        self.db.tag_setzen(date(2031, 6, 16), 480, 0, "", "", kommen=960, gehen=1440, pause=0)
        self.assertEqual(self.hinweis(), [])                                    # Gehen 24:00 endet noch am Tag des Kommens
        self.db.tag_setzen(date(2031, 6, 16), 480, 0, "", "", kommen=961, gehen=1441, pause=0)
        self.assertEqual([e["id"] for e in self.hinweis()], ["stempel-mitternacht"])

    def test_nicht_ohne_uhrzeiten_modul_oder_bei_regel_an(self):
        self.assertEqual(self.hinweis(), [])                                    # leere Datenbank
        self.db.tag_setzen(date(2031, 6, 16), 480, 0, "", "")
        self.assertEqual(self.hinweis(), [])                                    # nur Dauer, nie gestempelt
        self.db.tag_setzen(date(2031, 6, 16), 480, 0, "", "", kommen=1200, gehen=1710, pause=30)
        konfig.aendern({"stempel_mitternacht": True}, "rueckwirkend")
        self.assertEqual(self.hinweis(), [])
        konfig.zuruecksetzen()
        konfig.aendern({"module_aus": ["stempel"]}, "rueckwirkend")
        self.assertEqual(self.hinweis(), [])


class Verfall(unittest.TestCase):
    """Prüft den Hinweis auf verfallenden Urlaub: Vorlauf, Stufen, Herkunftsjahr, ältestes Konto zuerst und halbe Tage."""
    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_verfaellt_am(self):
        self.assertEqual(urlaub.verfaellt_am(2028), date(2031, 12, 31))

    def _verfall(self, db, heute):
        """Liefert die Einträge zum verfallenden Urlaub."""
        return [e for e in zutun.eintraege(db, heute, {}) if e["id"].startswith("urlaub-verfaellt")]

    def test_neunzig_tage_vorher(self):
        """Früh genug zum Planen (Auftrag A7, 25.11.2026): ab 90 Tagen vor dem Verfall statt 60, mit Datum und Resttagen."""
        db = frisch()
        db.konto_setzen(2028, 5)
        self.assertEqual(self._verfall(db, date(2031, 10, 1)), [])               # 91 Tage vor dem Verfall
        e = self._verfall(db, date(2031, 10, 2))                                  # 90 Tage vor dem Verfall
        self.assertEqual(e[0]["stufe"], "gelb")
        self.assertEqual(e[0]["text"], "5 Tage angesparter Urlaub aus 2028 verfallen am 31.12.2031 (in 90 Tagen).")
        self.assertEqual(self._verfall(db, date(2032, 1, 1)), [])                # nach Silvester verfallen, nicht mehr nutzbar

    def test_rot_in_den_letzten_zwei_wochen(self):
        db = frisch()
        db.konto_setzen(2028, 5)
        self.assertEqual(self._verfall(db, date(2031, 12, 16))[0]["stufe"], "gelb")   # 15 Tage vorher
        self.assertEqual(self._verfall(db, date(2031, 12, 17))[0]["stufe"], "rot")    # 14 Tage vorher

    def test_letzter_tag_und_ein_tag(self):
        db = frisch()
        db.konto_setzen(2028, 1)
        self.assertEqual(self._verfall(db, date(2031, 12, 30))[0]["text"], "1 Tag angesparter Urlaub aus 2028 verfällt am 31.12.2031 (in 1 Tag).")
        self.assertEqual(self._verfall(db, date(2031, 12, 31))[0]["text"], "1 Tag angesparter Urlaub aus 2028 verfällt am 31.12.2031 (heute).")

    def test_kennung_mit_herkunftsjahr(self):
        """„Nicht mehr zeigen“ merkt sich die Kennung; mit dem Herkunftsjahr gilt das Abhaken nicht für das Konto des nächsten Jahres."""
        db = frisch()
        db.konto_setzen(2028, 5)
        db.konto_setzen(2029, 3)
        self.assertEqual(ids(self._verfall(db, date(2031, 12, 1))), ["urlaub-verfaellt-2028"])
        self.assertEqual(ids(self._verfall(db, date(2032, 12, 1))), ["urlaub-verfaellt-2029"])

    def test_genommen_und_aeltestes_zuerst(self):
        db = frisch()
        db.konto_setzen(2028, 2)
        db.konto_setzen(2029, 4)
        db.tag_setzen(date(2031, 3, 3), 0, 0, "angespart", "", 2028)
        db.tag_setzen(date(2031, 3, 4), 0, 0, "angespart", "", 2028)
        self.assertEqual(self._verfall(db, date(2031, 12, 1)), [])               # 2028 aufgebraucht, 2029 verfällt erst 2032

    def test_wochenende_kostet_nichts(self):
        """Zu tun zählt genommene Tage wie der Bericht nur an Werktagen (Fund pruefen:d, Stufe d): Sa 01.03. und So 02.03.2031 lassen den Rest stehen."""
        db = frisch()
        db.konto_setzen(2028, 2)
        db.tag_setzen(date(2031, 3, 1), 0, 0, "angespart", "", 2028)
        db.tag_setzen(date(2031, 3, 2), 0, 0, "angespart", "", 2028)
        self.assertIn("2 Tage", self._verfall(db, date(2031, 12, 1))[0]["text"])

    def test_halbe_tage_und_modul_aus(self):
        db = frisch()
        db.konto_setzen(2028, 1.5)
        self.assertIn("1,5", self._verfall(db, date(2031, 12, 20))[0]["text"])
        konfig.aendern({"module_aus": ["angespart"]}, "rueckwirkend")
        self.assertEqual(self._verfall(db, date(2031, 12, 20)), [])


class MitEchtemHeute(unittest.TestCase):
    """Quote und Saldo: Der Rechenkern rechnet dort mit date.today(), deshalb liegen die Tage relativ zu heute. Attest mit festem Tag."""
    def setUp(self):
        """Merkt das heutige Datum."""
        self.heute = date.today()

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _ids(self, db):
        """Liefert die Kennungen der Zu-tun-Einträge für heute."""
        return ids(zutun.eintraege(db, self.heute, {}))

    def test_attest_fehlt_wie_auf_der_krank_seite(self):
        from kern import bericht
        db, heute = frisch(), date(2033, 5, 7)                              # Samstag nach Mo–Fr krank ohne Attest: Phase läuft noch
        for t in range(2, 7):
            db.tag_setzen(date(2033, 5, t), 0, 0, "krank", "")
        fehlt = bericht.krank(db, heute.year, heute)["attest_fehlt"]
        e = [x for x in zutun.eintraege(db, heute, {}) if x["id"] == "attest-fehlt"]
        self.assertEqual(fehlt, 2)
        self.assertEqual(e[0]["stufe"], "rot")
        self.assertIn(str(fehlt), e[0]["text"])
        konfig.aendern({"module_aus": ["krank"]}, "rueckwirkend")
        self.assertNotIn("attest-fehlt", ids(zutun.eintraege(db, heute, {})))

    def test_attest_fehlt_fuer_laufende_phase_aus_dem_vorjahr(self):
        """Phase 23.12. und 28.–31.12.2026 ohne Attest: Am Sa 02.01.2027 (nach Neujahr) läuft sie noch und steht in „Zu tun“;
        am Mo 04.01. ohne Eintrag ist sie vorbei; mit Kranktag am 04.01. zählen beide Jahre je einmal."""
        from kern import bericht
        db = frisch()
        for d in (date(2026, 12, 23), *(date(2026, 12, t) for t in range(28, 32))):
            db.tag_setzen(d, 0, 0, "krank", "")

        def attest(heute):
            """Liefert die Texte der Einträge „attest-fehlt“ am Tag heute."""
            return [e["text"] for e in zutun.eintraege(db, heute, {}) if e["id"] == "attest-fehlt"]
        vorjahr = bericht.krank(db, 2026, date(2027, 1, 2))["attest_fehlt"]
        self.assertTrue(vorjahr)
        self.assertIn(str(vorjahr), attest(date(2027, 1, 2))[0])
        self.assertEqual(attest(date(2027, 1, 4)), [])
        db.tag_setzen(date(2027, 1, 4), 0, 0, "krank", "")
        self.assertIn(str(vorjahr + 1), attest(date(2027, 1, 4))[0])

    def test_saldo_grenze(self):
        db = frisch()
        db.tag_setzen(self.heute, 0, 0, "urlaub", "")  # Konto beginnt heute ohne Saldo (ohne Eintrag zählte das Soll von heute, woche._summe)
        db.meta_setzen("gleitzeit_start_min", str(41 * 60))
        self.assertIn("saldo-grenze", self._ids(db))
        konfig.aendern({"zutun_saldo_grenze": 50}, "rueckwirkend")
        self.assertNotIn("saldo-grenze", self._ids(db))
        db.meta_setzen("gleitzeit_start_min", str(-51 * 60))
        self.assertIn("−", next(e for e in zutun.eintraege(db, self.heute, {}) if e["id"] == "saldo-grenze")["text"])
        db.meta_setzen("gleitzeit_start_min", "0")
        self.assertNotIn("saldo-grenze", self._ids(db))                      # 0 Minuten
        db.meta_setzen("gleitzeit_start_min", str(-60 * 60))
        konfig.aendern({"module_aus": ["gleitzeit"]}, "rueckwirkend")
        self.assertNotIn("saldo-grenze", self._ids(db))

    def test_saldo_grenze_minus_eigen(self):
        # funktionen.md 11: Plus 40, Minus 10; Grenze selbst noch kein Hinweis, eine Minute darüber schon
        konfig.aendern({"zutun_saldo_grenze": 40, "zutun_saldo_minus": 10}, "rueckwirkend")
        db = frisch()
        db.tag_setzen(self.heute, 0, 0, "urlaub", "")  # Konto beginnt heute ohne Saldo (ohne Eintrag zählte das Soll von heute, woche._summe)
        for stand, da in ((40 * 60, False), (40 * 60 + 1, True), (-10 * 60, False), (-10 * 60 - 1, True)):
            with self.subTest(stand=stand):
                db.meta_setzen("gleitzeit_start_min", str(stand))
                self.assertEqual("saldo-grenze" in self._ids(db), da)
        self.assertIn("im Minus", next(e for e in zutun.eintraege(db, self.heute, {}) if e["id"] == "saldo-grenze")["text"])
        self.assertIn("10:00", next(e for e in zutun.eintraege(db, self.heute, {}) if e["id"] == "saldo-grenze")["text"])

    def test_saldo_grenze_0_kein_hinweis(self):
        """Entscheidung vom 23.11.2026: Grenze 0 schaltet den Hinweis für diese Richtung ab, die andere Richtung bleibt (Grenze selbst kein Hinweis)."""
        db = frisch()
        db.tag_setzen(self.heute, 0, 0, "urlaub", "")  # Konto beginnt heute ohne Saldo (ohne Eintrag zählte das Soll von heute, woche._summe)
        for plus, minus, stand, da in ((40, 0, -999 * 60, False), (40, 0, 40 * 60 + 1, True), (0, 10, 999 * 60, False), (0, 10, 1, False),
                                       (0, 10, -10 * 60, False), (0, 10, -10 * 60 - 1, True), (0, 0, 999 * 60, False), (0, 0, -999 * 60, False)):
            with self.subTest(plus=plus, minus=minus, stand=stand):
                konfig.aendern({"zutun_saldo_grenze": plus, "zutun_saldo_minus": minus}, "rueckwirkend")
                db.meta_setzen("gleitzeit_start_min", str(stand))
                self.assertEqual("saldo-grenze" in self._ids(db), da)

    def test_quote_ueber_grenze_rot_nur_mit_grenze(self):
        """Fester Tag (1.12.2031): rot erst, wenn das Jahr nicht mehr zu halten ist; mit date.today() wäre das im Januar noch gelb."""
        db, heute = frisch(), date(2031, 12, 1)
        arbeit(db, date(2031, 1, 1), date(2031, 11, 30), ho=480, dst=0)
        e = next(x for x in zutun.eintraege(db, heute, {}) if x["id"] == "quote-grenze")
        self.assertEqual(e["stufe"], "rot")
        for modus in ("ohne", "kein", "nur"):
            konfig.aendern({"ho_modus": modus}, "rueckwirkend")
            self.assertNotIn("quote-grenze", ids(zutun.eintraege(db, heute, {})))

    def test_null_minuten_keine_quote(self):
        self.assertNotIn("quote-grenze", self._ids(frisch()))


class SaldoNullUmstellung(unittest.TestCase):
    """Umstellung 23.11.2026 („Hinweis ab Plus/Minus“ 0 = kein Hinweis): Regeln ohne konfig.SALDO_NULL_AUS stammen von einer älteren Fassung,
    dort hieß Minus 0 (oder fehlend) „wie Plus“. Beim Laden bekommen sie den Plus-Wert, damit sich nichts unbemerkt ändert; eine neue 0 bleibt 0."""

    def setUp(self):
        """Merkt die Werkseinstellungen ohne den Schalter SALDO_NULL_AUS und setzt sie nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        self.alt = {k: v for k, v in konfig.STANDARD.items() if k != konfig.SALDO_NULL_AUS}

    def laden(self, d):
        """Speichert d als Regeln (Tabelle meta) einer frischen Datenbank und lädt sie."""
        db = frisch()
        db.meta_setzen("konfig", json.dumps(d))
        konfig.laden(db)
        return db

    def grenzen(self):
        """(Plus, Minus) je Version."""
        return [(v["werte"]["zutun_saldo_grenze"], v["werte"]["zutun_saldo_minus"]) for v in konfig.VERSIONEN]

    def test_alte_versionen_minus_0_wird_plus(self):
        ohne_minus = {k: v for k, v in self.alt.items() if k != "zutun_saldo_minus"}
        self.laden({"versionen": [{"ab": "0001-01-01", "werte": {**self.alt, "zutun_saldo_grenze": 50, "zutun_saldo_minus": 0}},
                                  {"ab": "2026-01-01", "werte": {**ohne_minus, "zutun_saldo_grenze": 25}},
                                  {"ab": "2026-06-01", "werte": {**self.alt, "zutun_saldo_grenze": 30, "zutun_saldo_minus": 5}}]})
        self.assertEqual(self.grenzen(), [(50, 50), (25, 25), (30, 5)])
        self.assertTrue(all(v["werte"][konfig.SALDO_NULL_AUS] is True for v in konfig.VERSIONEN))

    def test_altes_format_ein_werteobjekt(self):
        self.laden({**self.alt, "zutun_saldo_grenze": 20, "zutun_saldo_minus": 0})
        self.assertEqual((konfig.CFG["zutun_saldo_grenze"], konfig.CFG["zutun_saldo_minus"]), (20, 20))

    def test_neue_0_bleibt_nach_speichern_und_laden(self):
        db = frisch()
        konfig.aendern({"zutun_saldo_grenze": 0, "zutun_saldo_minus": 0}, "rueckwirkend")
        for _ in range(2):
            konfig.speichern(db)
            konfig.laden(db)
            self.assertEqual(self.grenzen(), [(0, 0)])
        self.assertNotIn("zutun_saldo", json.dumps(konfig.UNBEKANNT))

    def test_umgestellt_wird_gespeichert(self):
        """Nach dem Speichern trägt die Datei die Kennung: eine spätere 0 heißt dann „kein Hinweis“."""
        db = self.laden({"versionen": [{"ab": "0001-01-01", "werte": {**self.alt, "zutun_saldo_minus": 0}}]})
        konfig.speichern(db)
        gespeichert = json.loads(db.meta_lesen("konfig"))["versionen"][0]["werte"]
        self.assertEqual((gespeichert["zutun_saldo_minus"], gespeichert[konfig.SALDO_NULL_AUS]), (40, True))

    def test_kennung_nur_true(self):
        for v in (False, 1, "ja", None):
            with self.subTest(v=v), self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen({konfig.SALDO_NULL_AUS: v})
        self.assertEqual(konfig.pruefen({konfig.SALDO_NULL_AUS: False}, True), {})

    def test_eigenes_profil_alt_und_neu(self):
        alt = konfig.profil_lesen(json.dumps({"werte": {**self.alt, "zutun_saldo_grenze": 30, "zutun_saldo_minus": 0}}))
        self.assertEqual(alt["werte"]["zutun_saldo_minus"], 30)
        neu = konfig.profil_lesen(json.dumps({"werte": {**konfig.STANDARD, "zutun_saldo_grenze": 30, "zutun_saldo_minus": 0}}))
        self.assertEqual(neu["werte"]["zutun_saldo_minus"], 0)

    def test_profil_aus_datei_ohne_kennung(self):
        """Feste und private Profile (konfig.mitgeliefert) ohne Kennung: Minus fehlend oder 0 wie Plus, wie vor der Umstellung."""
        werte = lambda w: konfig.mitgeliefert({"name": "Probe", "werte": w})[1]["werte"]["zutun_saldo_minus"]
        self.assertEqual(werte({"zutun_saldo_grenze": 20}), 20)
        self.assertEqual(werte({"zutun_saldo_grenze": 20, "zutun_saldo_minus": 0}), 20)
        self.assertEqual(werte({"zutun_saldo_grenze": 20, "zutun_saldo_minus": 0, konfig.SALDO_NULL_AUS: True}), 0)

    def test_profil_datei_importieren(self):
        """Profil-Datei einer älteren Fassung (Minus 0 = wie Plus): das eigene Profil bekommt den Plus-Wert; mit Kennung bleibt 0."""
        db = frisch()
        for name, werte, minus in (("Alt", {**self.alt, "zutun_saldo_grenze": 30, "zutun_saldo_minus": 0}, 30),
                                   ("Neu", {**konfig.STANDARD, "zutun_saldo_grenze": 30, "zutun_saldo_minus": 0}, 0)):
            konfig.profil_importieren(db, {"zeiterfassung_profil": konfig.PROFIL_DATEI_FORMAT, "name": name, "werte": werte, "akzent": "", "farbe": ""})
            gespeichert = json.loads(db.meta_lesen(konfig.PROFIL_VORSILBE + name))["werte"]
            self.assertEqual(gespeichert["zutun_saldo_minus"], minus, name)

    def test_sync_von_altem_geraet(self):
        """Satz „konfig“ eines Geräts vor der Umstellung (Sync-Format bis 6): Minus 0 gilt hier als Plus-Wert, der Hinweis im Minus bleibt."""
        from daten import sync
        db = frisch()
        v = json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {**self.alt, "zutun_saldo_grenze": 35, "zutun_saldo_minus": 0}}]})
        k, e = sync.satz_pruefen({"art": "meta", "schluessel": "konfig", "wert": {"v": v}, "zeit": "2033-01-01T00:00:00", "geraet": "e" * 16, "fassung": {"e" * 16: 5}})
        sync.zusammenfuehren(db, {k: e})
        self.assertEqual((konfig.CFG["zutun_saldo_grenze"], konfig.CFG["zutun_saldo_minus"]), (35, 35))
        db.meta_setzen("gleitzeit_start_min", str(-36 * 60))
        self.assertIn("saldo-grenze", [x["id"] for x in zutun.eintraege(db, date.today(), {})])


class DemoPasstZurKarte(unittest.TestCase):
    """Die Demo darf Einträge erzeugen, aber nur aus Modulen, die das Profil kennt, und keine Lücken (sie füllt jeden Arbeitstag)."""
    MODUL_VON = {"attest-fehlt": "krank", "urlaub-verfaellt": "angespart", "saldo-grenze": "gleitzeit", "tage-fehlen": "monat", "stempel-offen": "gehen_vergessen",
                 "stempel-vergessen": "stempel", "stempel-mitternacht": "stempel", "quote-monat": "horest"}

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_viele_zufallslaeufe(self):
        from daten import demo
        heute = date.today()
        for werte in ({}, {"ho_modus": "kein", "module_aus": ["krank", "gleitzeit", "angespart", "gehen_vergessen"]}):
            konfig.zuruecksetzen()
            if werte:
                konfig.aendern(werte, "rueckwirkend")
            for samen in range(8):
                db = frisch()
                demo.befuellen(db, heute, samen)
                r = zutun.eintraege(db, heute, {})
                self.assertNotIn("tage-fehlen", ids(r))
                for e in r:
                    self.assertNotIn(self.MODUL_VON.get(re.sub(r"-\d{4}$", "", e["id"]), "-"), werte.get("module_aus", []))
                    if werte.get("ho_modus") == "kein":
                        self.assertNotEqual(e["id"], "quote-grenze")



class Planungsjahre(unittest.TestCase):
    """Folgejahr zum Jahresende (Entscheidung des Entwicklers vom 24.11.2026): ab dem 1. November planen Urlaub, Sondertage und Einstellungen auch das Folgejahr."""

    def test_grenzen(self):
        self.assertEqual(zutun.PLAN_VORLAUF_MONAT, 11)
        for tag, jahre in ((date(2026, 10, 31), [2026]), (date(2026, 11, 1), [2026, 2027]), (date(2026, 12, 31), [2026, 2027]),
                           (date(2027, 1, 1), [2027]), (date(2028, 2, 29), [2028]), (datetime(2026, 11, 1, 0, 0), [2026, 2027])):
            self.assertEqual(zutun.planungsjahre(tag), jahre, tag)


class UrlaubPlanen(unittest.TestCase):
    """Zu tun im Dezember: „Urlaub <J+1> planen“ mit Ziel Planung (info, also „Nicht mehr zeigen“; die Kennung trägt das Jahr). Nur mit den Modulen Urlaub und Planung."""

    def setUp(self):
        """Legt eine frische Testdatenbank an und setzt die Einstellungen zurück."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def planen(self, tag):
        """Einträge „urlaub-planen-…“ am Tag."""
        return [e for e in zutun.eintraege(self.db, tag, {}) if e["id"].startswith("urlaub-planen")]

    def test_nur_im_dezember(self):
        self.assertEqual(self.planen(date(2026, 11, 30)), [])
        erwartet = [{"id": "urlaub-planen-2027", "stufe": "info", "text": "Urlaub 2027 planen", "knopf": "Zur Planung", "ziel": "#/urlaub/2027/planung"}]
        self.assertEqual(self.planen(date(2026, 12, 1)), erwartet)
        self.assertEqual(self.planen(datetime(2026, 12, 31, 23, 59)), erwartet)
        self.assertEqual(self.planen(date(2027, 1, 1)), [])
        self.assertEqual(ids(self.planen(date(2027, 12, 1))), ["urlaub-planen-2028"])     # nächstes Jahr neu, auch wenn 2027 abgehakt ist

    def test_nicht_ohne_urlaub_oder_planung(self):
        for aus in (["planung"], ["urlaub"]):
            konfig.zuruecksetzen()
            konfig.aendern({"module_aus": aus}, "rueckwirkend")
            self.assertEqual(self.planen(date(2026, 12, 1)), [], aus)


class JahreswechselZiel(unittest.TestCase):
    """Endprüfung 23.11.2026: „Stand ändern“ im Schritt Gleitzeit führt zu Person und Startwerte, wo der Gleitzeit-Stand steht."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_gleitzeit_auf_person(self):
        db = frisch()
        arbeit(db, date(2030, 12, 2), date(2030, 12, 6))
        karte = zutun.jahreswechsel(db, date(2031, 1, 10), {})
        schritt = next(x for x in karte["schritte"] if x["id"] == "gleitzeit")
        self.assertEqual(schritt["ziel"], "#/einstellungen/person")


class ZuTunUeberHttp(unittest.TestCase):
    """GET /api/zutun (Verdrahtung 18.11.2026): Antwortform, Datum der Sicherung aus der Anfrage nur, wenn gültig, keine Antwort aus dem Merker."""

    @classmethod
    def setUpClass(cls):
        """Ein Server auf einem leeren Ordner."""
        import threading
        import server
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Server beenden."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def holen(self, abfrage=""):
        """GET /api/zutun -> JSON."""
        import json
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{self.httpd.server_address[1]}/api/zutun{abfrage}") as r:
            return json.loads(r.read())

    def test_antwort_und_ungueltiges_datum(self):
        """Leere Datenbank: eine Liste; ein unsinniges oder fernes Datum wird ignoriert statt zu scheitern."""
        for abfrage in ("", "?letzte_sicherung=2026-11-18", "?letzte_sicherung=quatsch", "?letzte_sicherung=1900-01-01", "?letzte_sicherung=%3Cimg%3E"):
            antwort = self.holen(abfrage)
            self.assertIsInstance(antwort["eintraege"], list, abfrage)
            for e in antwort["eintraege"]:
                self.assertEqual(set(e), {"id", "stufe", "text", "knopf", "ziel"}, abfrage)


    def test_update_hinweise_aus_der_geraetedatei(self):
        """Fund K3-Gegenprüfung: update-da (GitHub meldet eine neuere Version, nur mit eingeschalteter Prüfung) und update-anderes-geraet
        (ein Gerät im Sync nutzt eine neuere) kommen über die Route an, nicht nur über zutun.eintraege."""
        from daten import sicherung, update
        import urheber
        from unittest import mock
        neu = "20991231.2359"
        for modul in (urheber, update):                                       # echte Version, unabhängig von der Prüfversion (Plan 8a)
            version = mock.patch.object(modul, "VERSION", "20261201.1742")
            version.start()
            self.addCleanup(version.stop)
        windows = mock.patch.dict(os.environ, HO_PLATTFORM="desktop")          # seit 06.12.2026: der Server ohne Anmeldedienst fragt nicht und zeigt nichts
        windows.start()
        self.addCleanup(windows.stop)
        try:
            sicherung.geraet_aendern(self.ordner, update_neueste=neu, sync_app_neueste=neu)
            e = {x["id"]: x for x in self.holen()["eintraege"]}
            self.assertEqual(e["update-da"]["ziel"], update.DOWNLOAD["desktop"])
            self.assertIn("update-anderes-geraet", e)
            sicherung.geraet_aendern(self.ordner, update_pruefen=False)
            self.assertNotIn("update-da", ids(self.holen()["eintraege"]))
        finally:
            sicherung.geraet_aendern(self.ordner, update_pruefen=True, update_neueste="", sync_app_neueste="")


class ServerOhneSync(unittest.TestCase):
    """Fund der Design-Prüfung 18.11.2026: Der Server hat immer seine eigene Ablage; ohne begonnene Synchronisierung darf die Karte kein Passwort verlangen."""

    def test_eigene_ablage_ohne_passwort_mahnt_nicht(self):
        """Art „lokal“, kein Passwort, nie synchronisiert: kein Eintrag; mit fremdem Ziel oder nach einer Synchronisierung schon."""
        from datetime import date
        from kern import zutun
        ohne = {"ziel": {"eingerichtet": True, "art": "lokal"}, "passwort": False, "letzter": None}
        self.assertFalse(zutun._sync(date(2026, 11, 18), ohne))
        self.assertTrue(zutun._sync(date(2026, 11, 18), {**ohne, "ziel": {"eingerichtet": True, "art": "server"}}))
        self.assertTrue(zutun._sync(date(2026, 11, 18), {**ohne, "letzter": {"ok": True, "zeit": "2026-11-17T10:00"}}))


class QuoteRotNurWennNichtZuHalten(unittest.TestCase):
    """quote-grenze rot nur, wenn die Jahresquote auch mit Büro in der ganzen geplanten Restzeit über der Grenze bliebe (wie die Quote-Ampel des
    Jahres und quote-monat rot); ist sie noch zu halten, meldet nur die Prognose (gelb). Abnahme 30.11.2026: der erste HO-Eintrag einer neuen Person
    stand sofort rot als „Homeoffice … über 80 %“."""
    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def stufen(self, db, heute):
        """(Kennung, Stufe) der Quote-Einträge am Tag heute."""
        return [(e["id"], e["stufe"]) for e in zutun._quote(db, heute, True)]

    def test_erster_ho_eintrag_nur_prognose_gelb(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 1, 0, "", "")                       # 1 Minute HO: Quote 100 %, aber das Jahr ist noch zu halten
        self.assertEqual(self.stufen(db, date(2031, 6, 3)), [("quote-grenze", "gelb")])

    def test_rest_des_jahres_reicht_nicht_rot(self):
        db = frisch()
        arbeit(db, date(2031, 1, 1), date(2031, 11, 30), ho=480, dst=0)
        self.assertEqual(self.stufen(db, date(2031, 12, 1)), [("quote-grenze", "rot")])

    def test_elternzeit_bis_jahresende_nichts_mehr_geplant_rot(self):
        db = frisch()
        arbeit(db, date(2031, 6, 2), date(2031, 6, 6), ho=480, dst=0)
        db.abschnitt_speichern(Abschnitt(date(2031, 6, 9), date(2031, 12, 31), 0.0, "elternzeit", ""))
        self.assertEqual(self.stufen(db, date(2031, 6, 7)), [("quote-grenze", "rot")])

    def test_jahreswechsel_neues_jahr_ohne_eintrag_still(self):
        db = frisch()
        arbeit(db, date(2031, 12, 1), date(2031, 12, 31), ho=480, dst=0)
        self.assertEqual(self.stufen(db, date(2031, 12, 31)), [("quote-grenze", "rot")])
        self.assertEqual(self.stufen(db, date(2032, 1, 1)), [])

    def test_schaltjahr_29_februar_zaehlt(self):
        db = frisch()
        db.tag_setzen(date(2032, 2, 29), 480, 0, "", "")                    # Sonntag im Schaltjahr, eingetragen: Quote 100 %, Jahr zu halten
        self.assertEqual(self.stufen(db, date(2032, 3, 1)), [("quote-grenze", "gelb")])


class Monatsnachweis(unittest.TestCase):
    """Zu tun ab dem ersten Soll-Tag eines Monats: „Monatsnachweis für <Vormonat> erstellen“ (info, Kennung mit Jahr und Monat, damit
    „Nicht mehr zeigen“ nur diesen Monat abhakt). Nur mit Modul monatsnachweis, Name oder Arbeitgeber im Kopf und Einträgen im Vormonat."""

    def setUp(self):
        """Frische Testdatenbank mit Modul Monatsnachweis (ab Werk nur bei „Nur Büro“ an), Kopf (Arbeitgeber) und Einträgen im November und Dezember 2030."""
        self.db = standard_db(self)
        konfig.aendern({"module_aus": []}, "rueckwirkend")
        self.db.nachweis_kopf_setzen({"arbeitgeber": "Musterfirma"})
        arbeit(self.db, date(2030, 11, 1), date(2030, 12, 31))

    def nachweis(self, tag):
        """Einträge „monatsnachweis-…“ am Tag."""
        return [e for e in zutun.eintraege(self.db, tag, {}) if e["id"].startswith("monatsnachweis")]

    def test_ab_erstem_soll_tag_mit_ziel_des_vormonats(self):
        erwartet = [{"id": "monatsnachweis-2030-11", "stufe": "info", "text": "Monatsnachweis für November 2030 erstellen",
                     "knopf": "Zum Nachweis", "ziel": "#/monatsnachweis/2030/11"}]
        self.assertEqual(self.nachweis(date(2030, 12, 2)), erwartet)      # Montag, erster Soll-Tag
        self.assertEqual(self.nachweis(date(2030, 12, 31)), erwartet)     # bleibt bis Monatsende („Später“ und „Nicht mehr zeigen“ blenden aus)

    def test_wochenende_am_monatsanfang_wartet(self):
        self.assertEqual(self.nachweis(date(2030, 12, 1)), [])            # Sonntag: noch kein Soll-Tag

    def test_jahreswechsel_neujahr_feiertag(self):
        self.assertEqual(self.nachweis(date(2031, 1, 1)), [])             # Neujahr ist Feiertag
        self.assertEqual(ids(self.nachweis(date(2031, 1, 2))), ["monatsnachweis-2030-12"])

    def test_feiertag_mitten_in_der_woche_am_ersten(self):
        arbeit(self.db, date(2031, 4, 1), date(2031, 4, 30))
        self.assertEqual(self.nachweis(date(2031, 5, 1)), [])             # 1. Mai, Donnerstag
        self.assertEqual(ids(self.nachweis(datetime(2031, 5, 2, 0, 0))), ["monatsnachweis-2031-04"])   # Mitternacht des ersten Soll-Tags

    def test_schaltjahr_februar(self):
        arbeit(self.db, date(2032, 2, 2), date(2032, 2, 29))
        self.assertEqual(self.nachweis(date(2032, 3, 1))[0]["text"], "Monatsnachweis für Februar 2032 erstellen")

    def test_ohne_soll_tag_im_monat_kein_eintrag(self):
        self.db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 1, 31), 0.0, "elternzeit", ""))
        self.assertEqual(self.nachweis(date(2031, 1, 31)), [])

    def test_teilzeit_nur_freitags(self):
        self.db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 8.0, "teilzeit", "Fr"))
        self.assertEqual(self.nachweis(date(2031, 1, 2)), [])             # Donnerstag: kein Soll-Tag der Teilzeit
        self.assertEqual(ids(self.nachweis(date(2031, 1, 3))), ["monatsnachweis-2030-12"])

    def test_ohne_eintrag_im_vormonat_kein_eintrag(self):
        self.assertEqual(self.nachweis(date(2030, 11, 3)), [])            # Oktober leer (Beginn im November)

    def test_ohne_kopf_kein_eintrag(self):
        self.db.nachweis_kopf_setzen({"arbeitgeber": ""})
        self.assertEqual(self.nachweis(date(2030, 12, 2)), [])
        self.db.nachweis_kopf_setzen({"name": "Muster"})
        self.assertEqual(len(self.nachweis(date(2030, 12, 2))), 1)

    def test_modul_aus_kein_eintrag(self):
        konfig.aendern({"module_aus": ["monatsnachweis"]}, "rueckwirkend")
        self.assertEqual(self.nachweis(date(2030, 12, 2)), [])

    def test_ab_werk_kein_eintrag(self):
        """Eingebaute Regeln (Entscheidung des Entwicklers 16.12.2026): Monatsnachweis aus, also keine Erinnerung."""
        konfig.zuruecksetzen()
        self.assertEqual(self.nachweis(date(2030, 12, 2)), [])


class StartwerteHinweis(unittest.TestCase):
    """Zu tun nach der Einrichtung „ab heute“ (U5): „Startwerte eintragen“ (info, eine Kennung je Jahr, also einmalig), nur im Jahr der Einrichtung,
    nicht bei einer Einrichtung am 1.1., nicht mehr, sobald Startwerte gespeichert sind; ohne gemerkten Tag (ältere Stände, „Seit Jahresbeginn“) nie."""

    def setUp(self):
        """Frische Testdatenbank, eingerichtet am 18.06.2031 „ab heute“."""
        self.db = standard_db(self)
        self.db.einrichtung_setzen("fertig", "heute", heute=date(2031, 6, 18))

    def hinweis(self, tag):
        """Einträge „startwerte-…“ am Tag."""
        return [e for e in zutun.eintraege(self.db, tag, {}) if e["id"].startswith("startwerte")]

    def test_im_einrichtungsjahr(self):
        erwartet = [{"id": "startwerte-2031", "stufe": "info", "text": "Hast du dieses Jahr schon Zeiten außerhalb der App? Dann trag sie als Startwerte ein.",
                     "knopf": "Startwerte eintragen", "ziel": "#/einstellungen/person"}]
        self.assertEqual(self.hinweis(date(2031, 6, 18)), erwartet)
        self.assertEqual(self.hinweis(datetime(2031, 12, 31, 23, 59)), erwartet)

    def test_nicht_im_folgejahr(self):
        self.assertEqual(self.hinweis(date(2032, 1, 1)), [])

    def test_nicht_bei_einrichtung_am_neujahrstag(self):
        self.db.einrichtung_setzen("fertig", "heute", heute=date(2032, 1, 1))
        self.assertEqual(self.hinweis(date(2032, 1, 2)), [])

    def test_schaltjahr(self):
        self.db.einrichtung_setzen("fertig", "heute", heute=date(2032, 2, 29))
        self.assertEqual(ids(self.hinweis(date(2032, 3, 1))), ["startwerte-2032"])

    def test_nicht_seit_jahresbeginn(self):
        self.db.einrichtung_setzen("fertig", "jahresbeginn", heute=date(2031, 6, 18))
        self.assertEqual(self.hinweis(date(2031, 6, 18)), [])

    def test_weg_mit_startwerten(self):
        self.db.startwerte_setzen({"ab": "2031-06-18", "ho_min": 600, "dst_min": 100, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                  "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertIsNotNone(self.db.startwerte_lesen())
        self.assertEqual(self.hinweis(date(2031, 6, 19)), [])

    def test_ohne_gemerkten_tag_nie(self):
        self.assertEqual([e for e in zutun.eintraege(frisch(), date(2031, 6, 18), {}) if e["id"].startswith("startwerte")], [])


class DatumNurEinmalFormatiert(unittest.TestCase):
    """Das Format TT.MM.JJJJ steht nur in bericht.de und der Konstante DATUM_DE; die anderen Stellen nutzen sie (Fund F17)."""
    APP = os.path.join(os.path.dirname(__file__), "..", "app")
    NUTZER = ("kern/zutun.py", "ausgabe/dokument.py", "routen/routen_zeiten.py")
    LITERAL = re.compile(r"""["']%d\.%m\.%Y["']""")

    def test_kein_eigenes_format(self):
        """Die Nutzer schreiben das Format nicht erneut aus; dokument.py nur einmal in DATUM_DE."""
        for name in self.NUTZER:
            with open(os.path.join(self.APP, name), encoding="utf-8") as f:
                treffer = self.LITERAL.findall(f.read())
            self.assertEqual(len(treffer), 1 if name == "ausgabe/dokument.py" else 0, name)

    def test_zutun_ohne_eigenen_helfer(self):
        """zutun nutzt bericht.de statt einer wortgleichen Kopie."""
        self.assertFalse(hasattr(zutun, "_de"))


if __name__ == "__main__":
    unittest.main()
