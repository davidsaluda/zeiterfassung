# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehlersuche 26.12.2026, Durchgang 4, Rechenkern und Sync: Der Dienst läuft über Mitternacht weiter, und eine Regel „ab diesem Datum“ beginnt.
Nur Wegwerf-Datenbanken mit erfundenen Tagen."""
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig, stempel
from kern import bericht, zutun
from tests.testhilfen import json_anfrage
from tests.vorlage import server_starten, standard_db

HEUTE = date.today()
MORGEN = HEUTE + timedelta(days=1)


def am(test: unittest.TestCase, tag: date) -> None:
    """Ab jetzt ist für Regeln und Berichte „tag“ heute, ohne Neustart und ohne Laden der Regeln."""
    fest = type("HeuteFest", (date,), {"today": classmethod(lambda c: tag)})
    for modul in (konfig, bericht):
        test.enterContext(mock.patch.object(modul, "date", fest))


class RegelBeginntUeberNacht(unittest.TestCase):
    """Die Regeln von heute wechseln mit dem Datum, nicht erst mit dem nächsten Speichern oder Neustart."""

    def setUp(self):
        """Dienst mit den Regeln ab Werk, dazu eine Teilzeit-Regel ab morgen."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        server_starten(self)
        self.konfig("PUT", {"modus": "ab_datum", "ab": MORGEN.isoformat(), "werte": {"wochenstunden": 20, "zeitformat": "dezimal"}})

    def konfig(self, methode: str, koerper=None) -> dict:
        """GET oder PUT /api/konfig mit Status 200; gibt die Antwort zurück."""
        status, antwort = json_anfrage(self.port, methode, "/api/konfig", koerper)
        self.assertEqual(status, 200, antwort)
        return antwort

    def test_einstellungen_zeigen_die_neuen_regeln(self):
        """Vor Mitternacht gilt noch der alte Wert, danach der neue, auch das Zeitformat der Auswertungen."""
        self.assertNotEqual(self.konfig("GET")["werte"]["wochenstunden"], 20)
        am(self, MORGEN)
        self.assertEqual(self.konfig("GET")["werte"]["wochenstunden"], 20)
        self.assertEqual(konfig.CFG["zeitformat"], "dezimal")

    def test_formular_speichert_die_alten_regeln_nicht_zurueck(self):
        """Die Seite schickt alle gezeigten Felder mit: Eine andere Änderung am Morgen danach hebt die Teilzeit nicht wieder auf."""
        am(self, MORGEN)
        werte = self.konfig("GET")["werte"]
        self.konfig("PUT", {"modus": "ab_heute", "werte": {f: werte[f] for f in ("wochenstunden", "arbeitstage")} | {"urlaub_tage": 29}})
        self.assertEqual((konfig.fuer(MORGEN)["wochenstunden"], konfig.fuer(MORGEN)["urlaub_tage"]), (20, 29))


class ResturlaubUeberNacht(unittest.TestCase):
    """Der gemerkte Resturlaub des laufenden Jahres folgt einer Regel, die über Nacht beginnt."""

    def test_uebertrag_ins_naechste_jahr(self):
        """„Urlaubstage pro Jahr“ ab dem 01.07.: Der Übertrag ins nächste Jahr stimmt am 01.07. ohne neuen Eintrag."""
        db = standard_db(self)
        db.tag_setzen(date(2026, 6, 1), 480, 0, "", "")
        konfig.aendern({"urlaub_tage": 28}, "ab_datum", "2026-07-01")
        am(self, date(2026, 6, 30))
        davor = bericht._uebertrag(db, 2027)[1]
        am(self, date(2026, 7, 1))
        self.assertEqual(bericht._uebertrag(db, 2027)[1], davor - 2)


class RegelnWaehrendDesWechsels(unittest.TestCase):
    """GET-Anfragen lesen ohne Schloss: Eine Antwort nennt nur die alten oder nur die neuen Regeln."""

    def test_uebersicht_waehrend_einer_aenderung(self):
        """Eine Änderung mitten in „Einstellungen lesen“: heutige Werte und Versionen gehören zum selben Stand."""
        db = standard_db(self)
        grenze = konfig.sicherung_tage

        def dazwischen(werte):
            """Ein anderer Zugriff ändert die Regeln, während die Antwort entsteht."""
            konfig.aendern_und_speichern(db, lambda: konfig.aendern({"ho_grenze": 60}, "rueckwirkend"))
            return grenze(werte)

        with mock.patch.object(konfig, "sicherung_tage", dazwischen):
            antwort = konfig.uebersicht()
        self.assertEqual(antwort["versionen"][-1]["werte"]["ho_grenze"], antwort["werte"]["ho_grenze"])
        self.assertEqual(konfig.fuer(HEUTE)["ho_grenze"], 60)


class ZuTiefVerschachtelteRegeln(unittest.TestCase):
    """Unlesbare Regeln in der Datenbank verhindern den Start nicht."""

    def test_eingebaute_regeln(self):
        """Wie bei anderem kaputten Text gelten die eingebauten Regeln."""
        db = standard_db(self)
        db.meta_setzen("konfig", "[" * 150_000)
        konfig.laden(db)
        self.assertEqual(konfig.CFG, konfig.STANDARD)



class UhrVoraus(unittest.TestCase):
    """Die laufende Uhr beginnt nach jetzt: Sie kommt von einem Gerät mit falschem Datum oder leicht vorgehender Zeit."""

    JETZT = datetime(2027, 3, 2, 10, 0)

    def setUp(self):
        """Leere Datenbank mit den eingebauten Regeln."""
        self.db = standard_db(self)

    def beginn(self, start: datetime, text: str, jetzt: datetime = JETZT) -> datetime:
        """Setzt die Uhr auf start, korrigiert den Beginn auf text und gibt den neuen Beginn zurück."""
        self.db.stempel_setzen("ho", start)
        stempel.beginn_korrigieren(self.db, jetzt, text)
        return self.db.stempel_lesen()["start"]

    def test_kuenftiger_tag_wird_heute(self):
        """Beginn morgen, über Silvester und am Schalttag: Die Korrektur legt ihn auf heute, danach bucht Gehen heute; auch mit „über Mitternacht“."""
        for mitternacht in (False, True):
            self.db = standard_db(self)                    # der erste Durchgang hat die Tage gebucht
            konfig.setzen({"stempel_mitternacht": mitternacht})
            for start, jetzt in ((datetime(2027, 3, 3, 8, 0), self.JETZT), (datetime(2028, 1, 1, 8, 0), datetime(2027, 12, 31, 10, 0)),
                                 (datetime(2028, 3, 1, 8, 0), datetime(2028, 2, 29, 10, 0))):
                with self.subTest(mitternacht=mitternacht, start=start):
                    self.assertEqual(self.beginn(start, "08:00", jetzt), jetzt.replace(hour=8))
                    self.assertEqual(stempel.stop(self.db, jetzt)["gebucht_datum"], jetzt.date().isoformat())

    def test_kuenftiger_tag_mit_versatz(self):
        """Wie im Dienst mit Ortszeit samt Versatz."""
        jetzt = self.JETZT.astimezone()
        self.assertEqual(self.beginn(datetime(2027, 3, 3, 8, 0).astimezone(), "08:00", jetzt), datetime(2027, 3, 2, 8, 0).astimezone())

    def test_kuenftiger_tag_kurz_vor_mitternacht(self):
        """23:59, Beginn 00:01 am Folgetag: „00:01“ meint gleich (gilt als jetzt), nicht den Anfang des Tages; „23:50“ meint heute."""
        jetzt, start = datetime(2027, 3, 2, 23, 59), datetime(2027, 3, 3, 0, 1)
        self.assertEqual(self.beginn(start, "00:01", jetzt), jetzt)
        self.assertEqual(self.beginn(start, "23:50", jetzt), datetime(2027, 3, 2, 23, 50))

    def test_kuenftiger_tag_prueft_weiter(self):
        """Auch heute nie in der Zukunft und nie über gebuchte Zeit; die Uhr bleibt dann, wie sie war."""
        self.db.tag_setzen(self.JETZT.date(), 60, 0, "", "", kommen=480, gehen=540)
        start = datetime(2027, 3, 3, 8, 0)
        for text, meldung in (("10:30", "Der Beginn liegt in der Zukunft"), ("08:30", stempel.UEBERSCHNEIDUNG.format(von="08:00", bis="09:00"))):
            with self.subTest(text=text):
                with self.assertRaises(stempel.StempelFehler) as f:
                    self.beginn(start, text)
                self.assertEqual((str(f.exception), self.db.stempel_lesen()["start"]), (meldung, start))

    def test_gehen_bei_vorgehender_uhr(self):
        """Bis 3 Minuten voraus beendet Gehen ohne Uhrzeit die Uhr, ohne zu buchen, auch über Mitternacht; darüber lehnt es ab."""
        kurz_vor = datetime(2027, 3, 2, 23, 59)
        for start, jetzt in ((datetime(2027, 3, 2, 10, 2), self.JETZT), (datetime(2027, 3, 2, 10, 3), self.JETZT), (datetime(2027, 3, 3, 0, 1), kurz_vor)):
            for als_pause in (False, True):
                with self.subTest(start=start, als_pause=als_pause):
                    self.db.stempel_setzen("ho", start)
                    r = stempel.stop(self.db, jetzt, als_pause=als_pause)
                    self.assertEqual((r["laeuft"], r["leer"], r["gebucht_min"], self.db.tage_alle()), (False, True, 0, []))
        self.db.stempel_setzen("ho", datetime(2027, 3, 2, 10, 4))
        with self.assertRaisesRegex(stempel.StempelFehler, "vor dem Beginn"):
            stempel.stop(self.db, self.JETZT)

    def test_gehen_bei_vorgehender_uhr_mit_uhrzeit(self):
        """Die Knöpfe „Gehen“ und „Pause“ schicken die Uhrzeit des Geräts mit: dasselbe Ergebnis, auch über Mitternacht (Ende davor und danach)."""
        kurz_vor, null_zwei = datetime(2027, 3, 2, 23, 59), datetime(2027, 3, 3, 0, 2)
        for start, jetzt, ende in ((datetime(2027, 3, 2, 10, 2), self.JETZT, "10:00"), (datetime(2027, 3, 2, 10, 2), self.JETZT, "9:59"),
                                   (datetime(2027, 3, 2, 10, 3), self.JETZT, "10:00"), (datetime(2027, 3, 2, 10, 2), self.JETZT, "10:02"),
                                   (null_zwei, kurz_vor, "23:59"), (null_zwei, kurz_vor, "00:00")):
            for mitternacht in (False, True):
                konfig.setzen({"stempel_mitternacht": mitternacht})
                for als_pause in (False, True):
                    with self.subTest(start=start, ende=ende, mitternacht=mitternacht, als_pause=als_pause):
                        self.db.stempel_setzen("ho", start)
                        r = stempel.stop(self.db, jetzt, ende, als_pause=als_pause)
                        self.assertEqual((r["laeuft"], r["leer"], r["ende"], self.db.tage_alle()), (False, True, start.isoformat(), []))

    def test_gehen_mit_uhrzeit_mit_versatz(self):
        """Wie im Dienst mit Ortszeit samt Versatz."""
        self.db.stempel_setzen("ho", datetime(2027, 3, 2, 10, 2).astimezone())
        self.assertTrue(stempel.stop(self.db, self.JETZT.astimezone(), "10:00")["leer"])

    def test_ende_vor_dem_beginn_bleibt_ein_fehler(self):
        """Ein Ende über 3 Minuten vor dem Beginn, ein unlesbares Ende und jedes Ende vor einem Beginn, der schon war, werden abgelehnt; die Uhr läuft weiter."""
        for start, ende in ((datetime(2027, 3, 2, 10, 2), "09:58"), (datetime(2027, 3, 2, 10, 2), "abc"), (datetime(2027, 3, 2, 10, 4), "10:01"),
                            (datetime(2027, 3, 2, 9, 0), "08:59"), (datetime(2027, 3, 2, 10, 0), "09:59")):
            with self.subTest(start=start, ende=ende):
                self.db.stempel_setzen("ho", start)
                with self.assertRaises(stempel.StempelFehler):
                    stempel.stop(self.db, self.JETZT, ende)
                self.assertEqual(self.db.stempel_lesen()["start"], start)

    def test_gehen_an_kuenftigem_tag_nennt_den_beginn(self):
        """Beginnt die Uhr an einem künftigen Tag, hilft kein Ende: Die Meldung verweist wie das Blatt auf den Beginn, auch über den Jahreswechsel; die Uhr läuft weiter."""
        for start, jetzt, tag in ((datetime(2027, 3, 3, 8, 0), self.JETZT, "03.03.2027"), (datetime(2028, 1, 1, 0, 3), datetime(2027, 12, 31, 23, 59), "01.01.2028")):
            for mitternacht in (False, True):
                konfig.setzen({"stempel_mitternacht": mitternacht})
                for ende in ("", "09:00"):
                    with self.subTest(start=start, ende=ende, mitternacht=mitternacht):
                        self.db.stempel_setzen("ho", start)
                        with self.assertRaises(stempel.StempelFehler) as fehler:
                            stempel.stop(self.db, jetzt, ende)
                        self.assertEqual(str(fehler.exception), f"Der Beginn liegt am {tag}, also in der Zukunft. Bitte den Beginn korrigieren.")
                        self.assertEqual(self.db.stempel_lesen()["start"], start)

    def test_ende_kurz_nach_vorgehendem_beginn_nach_mitternacht(self):
        """Beginn bis 3 Minuten voraus am nächsten Tag: Ein Ende innerhalb der Toleranz wird weiter gebucht."""
        self.db.stempel_setzen("ho", datetime(2027, 3, 3, 0, 1))
        self.assertEqual(stempel.stop(self.db, datetime(2027, 3, 2, 23, 59), "00:02")["ende"], "2027-03-03T00:02:00")

    def kuenftig(self, start: datetime, heute) -> list:
        """Setzt die Uhr auf start und liefert die Einträge „stempel-kuenftig“ und „stempel-offen“ aus „Zu tun“."""
        self.db.stempel_setzen("ho", start)
        return [e for e in zutun.eintraege(self.db, heute, {}) if e["id"] in ("stempel-kuenftig", "stempel-offen")]

    def test_zu_tun_nennt_kuenftigen_tag(self):
        """Beginn an einem künftigen Tag: „Zu tun“ führt zum Blatt der Uhr, auch ohne Modul „Gehen vergessen?“; später am selben Tag nicht."""
        eintrag = {"id": "stempel-kuenftig", "stufe": "rot", "text": "Die Stempeluhr beginnt erst am 01.01., 08:00 Uhr: Beginn korrigieren.",
                   "knopf": "Beginn korrigieren", "ziel": "#/start/stempel"}
        silvester = datetime(2027, 12, 31, 10, 0)
        for heute in (silvester, silvester.date()):
            for start in (datetime(2028, 1, 1, 8, 0), datetime(2028, 1, 1, 8, 0).astimezone()):
                with self.subTest(heute=heute, start=start):
                    self.assertEqual(self.kuenftig(start, heute), [eintrag])
        self.assertEqual(self.kuenftig(datetime(2027, 12, 31, 14, 0), silvester), [])
        konfig.setzen({"module_aus": ["gehen_vergessen"]})
        self.assertEqual(self.kuenftig(datetime(2028, 1, 1, 8, 0), silvester), [eintrag])
        konfig.setzen({"module_aus": ["stempel"]})
        self.assertEqual(self.kuenftig(datetime(2028, 1, 1, 8, 0), silvester), [])


if __name__ == "__main__":
    unittest.main()
