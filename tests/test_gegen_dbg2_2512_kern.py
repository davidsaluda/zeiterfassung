# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche 25.12.2026, Durchgang 2 (unabhängig vom Bauteam geschrieben, nur gegen das Verhalten): Db.aufnahme als eine
Transaktion neben Lesen und Nachtsicherung, Zwischenspeicher nach dem Wiederherstellen, Einträge eines Tages im Konflikt über drei Geräte,
Regeln speichern (Speicher und Datenbank gleich), Urlaub mit Elternzeit, Startwerten und Frist, Feiertage beim Wechsel des Bundeslands,
Regel-Versionen rückwirkend, Sammel-Import gegen die laufende Uhr, Prognose am letzten Arbeitstag. Erwartungen von Hand gerechnet, nur Wegwerf-Datenbanken."""
import http.client
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig, stempel, sync
from daten.db import Db
from kern import bericht, feiertage, regeln, woche
from kern.regeln import Abschnitt
from routen import routen_urlaub
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from routen.routen_einstellungen import EinstellungenRouten
from tests import test_gegen_dbg_2512_kern as g1  # als Modul: sonst liefen seine Testklassen hier doppelt
from tests.test_gegen_resturlaub import heute_ist
from tests.vorlage import frisch, server_starten, standard_db

TAG, FOLGETAG = g1.TAG, g1.FOLGETAG                       # Di 02.03.2027 ohne Feiertag und der Mittwoch danach
MONTAG = TAG - timedelta(days=1)
WARTEN_S = 10                                             # so lange darf ein Faden höchstens brauchen, bevor der Test als hängend gilt
KURZ_S = 0.3                                              # in dieser Zeit wäre ein Faden ohne Schloss längst fertig


class Absicht(Exception):
    """Vom Test ausgelöster Fehler mitten in einer Aktion."""


class AufnahmeNebenAnderenFaeden(unittest.TestCase):
    """Während db.aufnahme schreibt, sehen andere Fäden nie einen halben Stand; nach einem Fehler bleibt nichts davon übrig."""

    def setUp(self):
        """Datenbank mit einem Tag."""
        self.db = standard_db(self)
        self.db.tag_setzen(TAG, 60, 0, "", "alt")

    def im_faden(self, fn) -> tuple:
        """Startet fn in einem eigenen Faden. Rückgabe: (Faden, Liste mit dem Ergebnis, leer bis er fertig ist)."""
        ergebnis = []
        faden = threading.Thread(target=lambda: ergebnis.append(fn()), daemon=True)
        faden.start()
        faden.join(KURZ_S)
        return faden, ergebnis

    def fertig(self, faden, ergebnis: list):
        """Wartet auf den Faden und gibt sein Ergebnis zurück."""
        faden.join(WARTEN_S)
        self.assertTrue(ergebnis, "Der Faden hängt oder ist gescheitert")
        return ergebnis[0]

    def notizen(self, db) -> list:
        """Notizen aller Tage nach Datum."""
        return [t.notiz for t in db.tage_alle()]

    def test_lesen_wartet_auf_den_ganzen_stand(self):
        with self.db.aufnahme():
            self.db.tag_setzen(TAG, 0, 0, "", "neu")
            lesen = self.im_faden(lambda: self.notizen(self.db))
            self.assertEqual(lesen[1], [], "Der andere Faden las mitten in der Aktion")
            self.db.tag_setzen(FOLGETAG, 0, 0, "", "neu")
        self.assertEqual(self.fertig(*lesen), ["neu", "neu"])

    def test_nach_einem_fehler_gilt_ueberall_der_alte_stand(self):
        """Auch der Zwischenspeicher, den die Aktion selbst schon mit neuen Werten gefüllt hat, und die laufenden Summen."""
        vorher = woche.konto(self.db, FOLGETAG)
        with self.assertRaises(Absicht):
            with self.db.aufnahme():
                self.db.tag_setzen(TAG, 600, 0, "", "neu")
                self.db.meta_setzen("buero_pro_woche", "3")
                self.assertEqual(self.notizen(self.db), ["neu"])
                self.assertNotEqual(woche.konto(self.db, FOLGETAG), vorher)
                lesen = self.im_faden(lambda: self.notizen(self.db))
                raise Absicht
        self.assertEqual(self.fertig(*lesen), ["alt"])
        self.assertEqual(woche.konto(self.db, FOLGETAG), vorher)
        self.assertIsNone(self.db.meta_lesen("buero_pro_woche"))
        self.db.tag_setzen(FOLGETAG, 0, 0, "", "danach")     # die nächste Aktion läuft wieder in einer eigenen Transaktion
        self.assertEqual(self.notizen(Db(self.db.pfad)), ["alt", "danach"])

    def test_nachtsicherung_enthaelt_nie_einen_halben_stand(self):
        with tempfile.TemporaryDirectory() as ordner:
            with self.db.aufnahme():
                self.db.tag_setzen(TAG, 0, 0, "", "neu")
                sichern = self.im_faden(lambda: self.db.sicherung(ordner))
                self.assertEqual(sichern[1], [])
                self.db.tag_setzen(FOLGETAG, 0, 0, "", "neu")
            self.assertEqual(self.notizen(Db(self.fertig(*sichern))), ["neu", "neu"])


class NachDemWiederherstellen(unittest.TestCase):
    """Nach dem Einspielen rechnet die laufende App sofort wie nach einem Neustart; ein abgelehntes Einspielen ändert nichts."""

    def setUp(self):
        """Sicherung mit einem Urlaubstag, danach ein anderer Stand; alle Zwischenspeicher sind gefüllt."""
        self.db = standard_db(self)
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.davor = os.path.join(ordner.name, "davor")
        self.alt = os.path.join(ordner.name, "alt.db")
        self.db.tag_setzen(date(2026, 3, 3), 0, 0, "urlaub", "")
        self.db.tag_setzen(TAG, 600, 0, "", "")
        with open(self.alt, "wb") as f:
            f.write(self.db.sicherung_bytes())
        self.db.tag_setzen(date(2026, 3, 4), 0, 0, "urlaub", "")
        self.db.tag_setzen(TAG, 0, 300, "", "")
        self.zahlen(self.db)

    def zahlen(self, db) -> tuple:
        """Übertrag, Konto und Jahressumme: Werte aus den Zwischenspeichern der App."""
        return bericht.urlaub_stand(db, 2027)["uebertrag"], woche.konto(db, FOLGETAG), bericht.jahr_summe(db, 2027)["ist_min"]

    def test_zahlen_wie_nach_einem_neustart(self):
        for neuester in (False, True):
            with self.subTest(neuester_stand=neuester):
                self.db.tag_setzen(TAG, 0, 300, "", "")
                self.zahlen(self.db)
                self.db.wiederherstellen(self.alt, self.davor, neuester_stand=neuester)
                self.assertEqual(self.zahlen(self.db), self.zahlen(Db(self.db.pfad)))
                self.assertEqual(self.zahlen(self.db)[2], 600)
                self.db.tag_setzen(MONTAG, 60, 0, "", "")    # erster Schreibzugriff danach: auch die laufenden Summen rechnen neu
                self.assertEqual(self.zahlen(self.db), self.zahlen(Db(self.db.pfad)))

    def test_abgelehntes_einspielen_aendert_nichts(self):
        vorher, uhr = self.zahlen(self.db), datetime(2027, 3, 3, 8, 0)
        self.db.stempel_setzen("ho", uhr)
        fassungen = self.db.saetze()
        with mock.patch.object(Db, "_neu_stempeln", side_effect=sqlite3.OperationalError("disk I/O error")), mock.patch("builtins.print"):
            with self.assertRaises(konfig.Meldung) as f:
                self.db.wiederherstellen(self.alt, self.davor, neuester_stand=True)
        self.assertNotIn("disk", str(f.exception))
        self.assertEqual((self.zahlen(self.db), self.db.saetze(), self.db.stempel_lesen()["start"]), (vorher, fassungen, uhr))
        self.db.tag_setzen(MONTAG, 60, 0, "", "")
        self.assertEqual(self.zahlen(self.db), self.zahlen(Db(self.db.pfad)))


class EintraegeUndTagBleibenZusammen(g1.Geraete):
    """Nach der Wahl in einem Konflikt zeigt der Tag die Einträge, mit denen er gespeichert wurde, auf jedem Gerät."""

    EIN_BLOCK, EIN_EINTRAG = [g1.block("ho", "08:00", "12:00")], [["ho", 480, 720, 0, 240]]

    def test_gleiche_eintraege_danach_hier_geaendert_und_anderer_tag_gewinnt(self):
        """Beide Geräte tragen dieselben Zeiten mit anderer Notiz ein: Konflikt nur am Tag. b macht daraus vor der Wahl einen Urlaubstag (ohne
        Einträge) und nimmt dann doch den Tag von a: Er muss mit seinen Einträgen kommen, und a darf seine nicht verlieren."""
        g1.speichern(self.a, TAG, g1.ZWEI_BLOECKE, notiz="von a")
        g1.speichern(self.b, TAG, g1.ZWEI_BLOECKE, notiz="von b")
        for n in "aba":
            self.lauf(n)
        self.assertIn(("tag", TAG.isoformat()), self.b.konflikte())
        self.spaeter()
        g1.speichern(self.b, TAG, art="urlaub")
        sync.alle_entscheiden(self.b, sync.DORT)
        self.alle_runden()
        for n, db in self.db.items():
            with self.subTest(geraet=n):
                self.assertFalse(db.konflikte())
                self.assertEqual((g1.tag_am(db, TAG).notiz, g1.eintraege_am(db, TAG)), ("von a", g1.ZWEI_EINTRAEGE))

    def test_ueberall_gleiche_eintraege_ueberstehen_die_wahl(self):
        """Die Liste steht auf beiden Geräten samt Fassung gleich und fehlt deshalb unter den gelesenen Sätzen: Sie gilt trotzdem als Liste des
        anderen Tags, die Wahl löscht sie nicht."""
        for wahl, notiz in ((sync.DORT, "von a"), (sync.HIER, "von b")):
            self.tearDown()
            self.setUp()
            g1.speichern(self.a, TAG, g1.ZWEI_BLOECKE, notiz="von a")
            g1.speichern(self.b, TAG, g1.ZWEI_BLOECKE, notiz="von b")
            self.alle_runden()
            self.spaeter()
            g1.speichern(self.a, FOLGETAG, g1.ZWEI_BLOECKE)      # neue Datei von a: b liest den Konflikt noch einmal
            self.alle_runden()
            sync.alle_entscheiden(self.b, wahl)
            self.alle_runden()
            for n, db in self.db.items():
                with self.subTest(wahl=wahl, geraet=n):
                    self.assertEqual((g1.tag_am(db, TAG).notiz, g1.eintraege_am(db, TAG)), (notiz, g1.ZWEI_EINTRAEGE))

    def drei_geraete(self) -> None:
        """c trägt den Tag ein und synchronisiert, b trägt dieselben Zeiten mit anderer Notiz ein, c ändert die Zeiten. a schaut nur zu."""
        self.tearDown()
        self.setUp()
        self.o["c"], self.jetzt["c"] = os.path.join(self.t.name, "c"), self.jetzt["a"]
        self.db["c"] = self.neu("c")
        g1.speichern(self.db["c"], TAG, g1.ZWEI_BLOECKE, notiz="c alt")
        self.lauf("c")
        g1.speichern(self.b, TAG, g1.ZWEI_BLOECKE, notiz="von b")
        self.spaeter()
        g1.speichern(self.db["c"], TAG, self.EIN_BLOCK, notiz="von c")
        self.alle_runden()

    def test_drittes_geraet_entscheidet(self):
        """Gleich welcher Tag gewinnt: Seine Einträge gewinnen mit, auch wenn das entscheidende Gerät den Tag nie selbst geändert hat."""
        gespeichert = {"von b": g1.ZWEI_EINTRAEGE, "von c": self.EIN_EINTRAG}
        for wahl in (sync.HIER, sync.DORT):
            self.drei_geraete()
            self.assertIn(("tag", TAG.isoformat()), self.a.konflikte())
            self.spaeter()
            sync.alle_entscheiden(self.a, wahl)
            self.alle_runden()
            for n, db in self.db.items():
                with self.subTest(wahl=wahl, geraet=n):
                    self.assertFalse(db.konflikte())
                    self.assertEqual(g1.eintraege_am(db, TAG), gespeichert[g1.tag_am(db, TAG).notiz])


class AbschnitteGleicherZeitraum(g1.Geraete):
    """Zwei Abschnitte mit gleichem Beginn und gleichem Ende: Auf jedem Gerät gilt derselbe, gleich in welcher Reihenfolge sie entstanden sind."""

    def test_geaenderter_zeitraum_gilt_ueberall_gleich(self):
        """a legt den Abschnitt mit 10 h auf den Zeitraum des zweiten (20 h) und ändert ihn auf 30 h: am 02.03.2027 gelten überall 20 h / 5 = 4:00."""
        halbjahr = date(2027, 1, 1), date(2027, 6, 30)
        nr = self.a.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 6, 30), 10.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        self.a.abschnitt_speichern(Abschnitt(*halbjahr, 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        self.alle_runden()
        self.spaeter()
        self.a.abschnitt_speichern(Abschnitt(*halbjahr, 30.0, "teilzeit", "Mo,Di,Mi,Do,Fr", nr))
        self.alle_runden()
        for n, db in self.db.items():
            for liste in (db.abschnitte(), db.abschnitte(2027)):
                with self.subTest(geraet=n):
                    self.assertEqual([a.wochenstunden for a in liste], [20.0, 30.0])
                    self.assertEqual(regeln.tagessoll_min(TAG, liste), 240)
                    self.assertFalse(db.konflikte())


class RegelnSpeichern(unittest.TestCase):
    """PUT und DELETE /api/konfig: Speicher und Datenbank tragen danach denselben Stand, auch wenn der Tag dazwischen wechselt."""

    def setUp(self):
        """Datenbank mit zwei Versionen und einem Wert, den erst eine neuere App kennt."""
        self.db = standard_db(self)
        konfig.aendern({"wochenstunden": 35.0}, "ab_datum", "2027-03-01")
        konfig.speichern(self.db)
        roh = json.loads(self.db.meta_lesen("konfig"))
        for v in roh["versionen"]:
            v["werte"]["neue_regel"] = "bleibt"
        self.db.meta_setzen("konfig", json.dumps(roh))
        konfig.laden(self.db)
        self.routen = EinstellungenRouten()

    def stand(self) -> tuple:
        """Versionen und weitergereichte Werte im Speicher."""
        return json.loads(json.dumps([konfig.VERSIONEN, konfig.UNBEKANNT]))

    def wie_gespeichert(self) -> None:
        """Der Speicher gleicht dem, was ein Neustart aus der Datenbank läse; der fremde Wert steht in jeder Version."""
        im_speicher = self.stand()
        konfig.laden(self.db)
        self.assertEqual(im_speicher, self.stand())
        self.assertEqual({v["werte"].get("neue_regel") for v in json.loads(self.db.meta_lesen("konfig"))["versionen"]}, {"bleibt"})

    def test_jeder_modus(self):
        for modus, ab in (("ab_heute", None), ("ab_datum", "2027-02-01"), ("ab_datum_folgend", "2028-02-29"), ("ueberall", None), ("rueckwirkend", None)):
            with self.subTest(modus=modus):
                self.routen._konfig_speichern(self.db, {"urlaub_tage": 28, "feiertage_eigen": [["02-29", "Schalttag"]]}, {"modus": modus, "ab": ab})
                self.wie_gespeichert()

    def test_version_loeschen(self):
        self.routen._regeln_speichern(self.db, lambda: konfig.loeschen("2027-03-01"))
        self.wie_gespeichert()
        self.assertEqual([v["ab"] for v in konfig.VERSIONEN], [konfig.BEGINN])

    def test_mitternacht_nach_dem_schreiben(self):
        """Der Tag wechselt nach dem Schreiben: „ab heute“ meint in Speicher und Datenbank denselben Tag."""
        speichern, silvester, neujahr = konfig.speichern, heute_ist(date(2026, 12, 31)), heute_ist(date(2027, 1, 1))

        def danach_neujahr(db):
            """Wie konfig.speichern, danach ist Neujahr."""
            speichern(db)
            silvester.__exit__(None, None, None)
            neujahr.__enter__()
            self.addCleanup(neujahr.__exit__, None, None, None)
        silvester.__enter__()
        with mock.patch.object(konfig, "speichern", danach_neujahr):
            self.routen._konfig_speichern(self.db, {"urlaub_tage": 28}, {"modus": "ab_heute"})
        self.assertIn("2026-12-31", self.db.meta_lesen("konfig"))
        self.assertEqual([v["ab"] for v in konfig.VERSIONEN], [v["ab"] for v in json.loads(self.db.meta_lesen("konfig"))["versionen"]])


class UrlaubImWechsel(unittest.TestCase):
    """Urlaubskonten mit Elternzeit, Teilzeit, Startwerten mitten im Jahr und Frist."""

    def setUp(self):
        """Leere Datenbank, Beamte Bayern (Frist 30.06., danach Ansparen)."""
        self.db = standard_db(self)
        konfig.setzen({"dienstverhaeltnis": "beamte_by", "elternzeit_kuerzen": True})

    def test_nur_volle_monate_elternzeit_kuerzen_auch_im_schaltjahr(self):
        """Je voller Monat 1/12 von 30 = 2,5 Tage, Rest aufgerundet. Februar 2028 ist erst mit dem 29. voll, Teilzeit kürzt nie."""
        for von, bis, stunden, anspruch in ((date(2027, 3, 15), date(2027, 6, 30), 0.0, 23), (date(2028, 2, 1), date(2028, 2, 28), 0.0, 30),
                                            (date(2028, 2, 1), date(2028, 2, 29), 0.0, 28), (date(2027, 1, 1), date(2027, 12, 31), 20.0, 30)):
            with self.subTest(von=von, bis=bis, stunden=stunden):
                nr = self.db.abschnitt_speichern(Abschnitt(von, bis, stunden, regeln.ELTERNZEIT, ""))
                self.assertEqual(bericht.urlaub_stand(self.db, von.year)["anspruch"], anspruch)
                self.db.abschnitt_loeschen(nr)

    def test_elternzeit_ueber_den_jahreswechsel_bis_zur_frist(self):
        """Elternzeit 01.11.2026 bis 31.01.2027: 2026 zwei Monate (30 − 5 = 25), 2027 einer (27,5 → 28). 2026 genommen 3, Rest 22.
        Bis 30.06.2027 zwei Tage: 20 offen, angespart höchstens die Hälfte des gekürzten Anspruchs in ganzen Tagen (12), 8 verfallen."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2027, 1, 31), 0.0, regeln.ELTERNZEIT, ""))
        for d in (date(2026, 3, 3), date(2026, 3, 4), date(2026, 3, 5), date(2027, 6, 29), date(2027, 6, 30), date(2027, 7, 1)):
            g1.speichern(self.db, d, art="urlaub")
        with heute_ist(date(2027, 7, 1)):
            u = bericht.urlaub_stand(self.db, 2027)
        self.assertEqual((u["anspruch"], u["uebertrag"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["rest"]), (28, 22, 20, 12, 8, 27))
        self.assertEqual(u["verlauf"][-1]["rest_nach"], u["rest"])

    def test_startwerte_mitten_im_jahr(self):
        """Ab Mo 10.05.2027 mit 4 Tagen Start-Urlaub. Der Urlaub vom 02.03. liegt davor und zählt nicht. Rest 30 − 4 − 1 = 25; 2028 zur Frist
        nichts genommen: 25 offen, 15 angespart, 10 verfallen."""
        for d in (TAG, date(2027, 5, 11)):
            g1.speichern(self.db, d, art="urlaub")
        self.db.tag_setzen(date(2027, 5, 10), 480, 0, "", "")
        with heute_ist(date(2028, 7, 1)):
            bericht.startwerte_speichern(self.db, {"ab": "2027-05-10", "ho_min": 600, "dst_min": 300, "urlaub": 4, "gleittage": 0, "krank": 0,
                                                   "kind_krank": 0, "gleitzeit_min": 0}, date(2028, 7, 1))
            u, v = bericht.urlaub_stand(self.db, 2027), bericht.urlaub_stand(self.db, 2028)
            jahr = bericht.jahr_summe(self.db, 2027)
        self.assertEqual((u["genommen"], u["rest"], u["uebertrag"]), (5, 25, 0))
        self.assertEqual([m["rest_nach"] for m in u["verlauf"][3:6]], [30, 25, 25])
        self.assertEqual((v["uebertrag"], v["frist_offen"], v["frist_angespart"], v["frist_verfallen"], v["rest"]), (25, 25, 15, 10, 30))
        self.assertEqual((jahr["ho_min"], jahr["dst_min"]), (1080, 300))

    def test_urlaubsangaben_ganz_oder_gar_nicht(self):
        """PUT /api/urlaub: Endet die App mitten im Speichern, stehen alle Angaben des Formulars da oder keine."""
        def stand(db) -> tuple:
            """Anspruch, freie Tage, Übertrag und Konten."""
            return db.jahr_einstellung(2027), [(k.herkunft, k.tage) for k in db.konten()]

        def pruefen(db) -> None:
            """Der Stand nach dem Neustart ist der leere oder der vollständige."""
            self.assertIn(stand(Db(db.pfad)), (leer, voll))
        eingabe = {"jahr": 2027, "anspruch": 28, "eigene_frei": [TAG.isoformat()], "uebertrag": 5, "konten": [{"herkunft": 2024, "tage": 3}]}
        fertig = frisch()
        leer = stand(fertig)
        routen_urlaub.urlaub_speichern(fertig, eingabe)
        voll = stand(fertig)
        g1.an_jeder_stelle(self, frisch, lambda db: routen_urlaub.urlaub_speichern(db, eingabe), pruefen)


class RegelVersionen(unittest.TestCase):
    """Bundesland, eigene Feiertage und Wochenstunden gelten je Tag nach der Version dieses Tages."""

    def setUp(self):
        """Leere Datenbank, Bayern, 40 Stunden."""
        self.db = standard_db(self)

    def test_wechsel_des_bundeslands_mitten_im_jahr(self):
        """Bis 30.06.2027 Bayern, dann Sachsen: Drei Könige und Fronleichnam noch frei, Allerheiligen nicht mehr, Buß- und Bettag (17.11.) dazu."""
        konfig.aendern({"bundesland": "SN"}, "ab_datum", "2027-07-01")
        frei = feiertage.feiertage(2027)
        for tag, erwartet in ((date(2027, 1, 6), True), (date(2027, 5, 27), True), (date(2027, 11, 1), False), (date(2027, 11, 17), True)):
            with self.subTest(tag=tag):
                self.assertEqual((tag in frei, regeln.ist_soll_tag(tag, set(), [])), (erwartet, not erwartet))

    def test_eigener_feiertag_am_schalttag(self):
        """Di 29.02.2028 ist frei, 2027 gibt es keinen Ersatztag; vor dem Beginn der Version (2024) gilt er nicht."""
        konfig.aendern({"feiertage_eigen": [["02-29", "Betriebsfest"]]}, "ab_datum", "2027-01-01")
        self.assertEqual(feiertage.feiertage(2028).get(date(2028, 2, 29)), "Betriebsfest")
        self.assertNotIn("Betriebsfest", feiertage.feiertage(2027).values())
        self.assertNotIn(date(2024, 2, 29), feiertage.feiertage(2024))

    def test_wochenstunden_rueckwirkend(self):
        """Mo bis Fr je 8:00 gearbeitet. Ab Mi 35 Std. (7:00): +180. Dazu ab Di 30 Std. (6:00), gilt nur bis zur nächsten Version: +120.
        Löschen der Versionen und „rückwirkend“ rechnen die gemerkten Summen neu."""
        for n in range(5):
            self.db.tag_setzen(MONTAG + timedelta(days=n), 0, 480, "", "")
        freitag = MONTAG + timedelta(days=4)
        for aendern, konto in ((lambda: None, 0), (lambda: konfig.aendern({"wochenstunden": 35.0}, "ab_datum", FOLGETAG), 180),
                               (lambda: konfig.aendern({"wochenstunden": 30.0}, "ab_datum", TAG), 300), (lambda: konfig.loeschen(FOLGETAG), 480),
                               (lambda: konfig.loeschen(TAG), 0), (lambda: konfig.aendern({"wochenstunden": 35.0}, "rueckwirkend"), 300)):
            aendern()
            with self.subTest(konto=konto):
                self.assertEqual(woche.konto(self.db, freitag), konto)


class ImportNebenDerUhr(unittest.TestCase):
    """Sammel-Import gegen die laufende Uhr: Ein Tag, der sie schneidet, lehnt den ganzen Zug ab."""

    def setUp(self):
        """Leere Datenbank mit den Standardregeln."""
        self.db = standard_db(self)

    def importieren(self, jetzt: datetime, *tage: tuple) -> dict:
        """Sammel-Import von (Datum, Kommen, Gehen) im Büro zur Zeit jetzt."""
        return rz.tage_import(self.db, {"tage": [{"datum": d.isoformat(), "kommen": k, "gehen": g, "ort": "dst"} for d, k, g in tage]}, jetzt)

    def test_schneidet_die_uhr(self):
        stempel.start(self.db, "ho", datetime(2027, 3, 2, 8, 0))
        with self.assertRaises(Fehler) as f:
            self.importieren(datetime(2027, 3, 2, 13, 0), (MONTAG, "08:00", "12:00"), (TAG, "07:00", "08:01"))
        self.assertEqual(f.exception.zusatz["anzahl_abgelehnt"], 1)
        self.assertEqual(self.db.tage_alle(), [])
        self.assertEqual(self.importieren(datetime(2027, 3, 2, 13, 0), (MONTAG, "08:00", "12:00"), (TAG, "07:00", "08:00"))["tage"], 2)

    def test_uhr_von_gestern_ueber_silvester(self):
        """Die Uhr läuft seit 31.12.2027 22:00. Neujahr 00:30 bis 01:00 und Silvester bis 24:30 schneiden sie, Silvester bis 22:00 nicht."""
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        silvester, jetzt = date(2027, 12, 31), datetime(2028, 1, 1, 2, 0)
        stempel.start(self.db, "ho", datetime(2027, 12, 31, 22, 0))
        for zeile in ((date(2028, 1, 1), "00:30", "01:00"), (silvester, "21:00", "24:30")):
            with self.subTest(zeile=zeile), self.assertRaises(Fehler):
                self.importieren(jetzt, zeile)
        self.assertEqual(self.importieren(jetzt, (silvester, "21:00", "22:00"))["tage"], 1)

    def test_doppeltes_datum_und_null_minuten(self):
        """Der spätere Eintrag gilt; ein Tag ohne Zeit, Art und Notiz legt nichts an."""
        r = rz.tage_import(self.db, {"tage": [{"datum": "2028-02-29", "ho": "8:00"}, {"datum": "2028-02-29", "dst": "6:00"},
                                              {"datum": "2028-03-01", "ho": "0:00", "dst": "0:00"}]})
        self.assertTrue(r["ok"])
        self.assertEqual([(t.datum, t.ho, t.dst) for t in self.db.tage_alle()], [(date(2028, 2, 29), 0, 360)])


class ImportRoute(unittest.TestCase):
    """POST /api/tage: nur mit JSON-Kopf und von der eigenen Seite, Grenzen, Fehler ohne Echo; abgelehnt heißt nichts gespeichert."""

    def setUp(self):
        """Startet einen Dienst mit leerer Datenbank."""
        server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)

    def senden(self, koerper, **koepfe) -> tuple:
        """Schickt den Körper als JSON; koepfe ergänzen oder ersetzen den JSON-Kopf. Rückgabe: (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=WARTEN_S)
        self.addCleanup(c.close)
        c.request("POST", "/api/tage", json.dumps(koerper), {"Content-Type": "application/json", **koepfe})
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")

    def test_kopf_und_herkunft(self):
        gut = {"tage": [{"datum": TAG.isoformat(), "ho": "8:00"}]}
        for koepfe in ({"Content-Type": "text/plain"}, {"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(koepfe=koepfe):
                self.assertIn(self.senden(gut, **koepfe)[0], (400, 403, 415))
                self.assertEqual(self.db.tage_alle(), [])
        self.assertEqual(self.senden(gut)[0], 200)

    def test_ungueltiges_ohne_echo(self):
        gut = {"datum": TAG.isoformat(), "ho": "8:00"}
        for schlecht in ({"datum": "<b>echo</b>"}, {"datum": "2027-02-29"}, {"datum": "1969-12-31"}, {"datum": "2201-01-01"},
                         {"datum": FOLGETAG.isoformat(), "art": "echo"}, {"datum": FOLGETAG.isoformat(), "ho": "echo"},
                         {"datum": FOLGETAG.isoformat(), "ho": "24:00"}, {"datum": FOLGETAG.isoformat(), "kommen": "08:00"}, "echo", None):
            with self.subTest(schlecht=schlecht):
                status, text = self.senden({"tage": [gut, schlecht]})
                self.assertEqual(status, 400)
                self.assertNotIn("echo", text)
                self.assertNotIn("Traceback", text)
                self.assertEqual(self.db.tage_alle(), [])


class PrognoseAmLetztenArbeitstag(unittest.TestCase):
    """Mo 31.05.2027, letzter Arbeitstag des Monats, in einer Woche mit vier Tagen im Juni. Bisher Mi 26.05. Homeoffice und Fr 28.05. Büro, je 8:00."""

    HEUTE = date(2027, 5, 31)

    def setUp(self):
        """Datenbank mit den beiden Tagen."""
        self.db = standard_db(self)
        self.db.tag_setzen(date(2027, 5, 26), 480, 0, "", "")
        self.db.tag_setzen(date(2027, 5, 28), 0, 480, "", "")

    def prognose(self) -> dict:
        """Monatsprognose für Mai am 31.05."""
        return bericht.prognose(self.db, 2027, 5, heute=self.HEUTE)

    def test_noch_nicht_gearbeitet(self):
        """Tempo 1 von 2 Tagen im Büro = 2,5 je Woche, am Montag also ein halber Tag: HO 480 + 240 von 1440 = 50 %."""
        p = self.prognose()
        self.assertEqual((p["rest_tage"], p["restwochen"], p["geplant"], p["gesamt"], p["rate"], p["quote_ende"]), (1, 1, "08:00", "24:00", 2.5, "50,00 %"))
        self.assertEqual([p["varianten"][n]["quote"] for n in (0, 5)], ["66,67 %", "33,33 %"])

    def test_stundenweise_befreit(self):
        """2:00 Arzttermin: nur noch 6:00 geplant, ohne Büro 480 + 360 von 1320, mit Büro 480 von 1320."""
        self.db.tag_setzen(self.HEUTE, 0, 0, "", "", befreit=120)
        p = self.prognose()
        self.assertEqual((p["geplant"], p["varianten"][0]["quote"], p["varianten"][5]["quote"]), ("06:00", "63,64 %", "36,36 %"))

    def test_nichts_mehr_geplant(self):
        """Gearbeitet (auch nur eine Minute), krank oder ein eigener freier Tag: keine Prognose."""
        for schreiben in (lambda: self.db.tag_setzen(self.HEUTE, 1, 0, "", ""), lambda: self.db.tag_setzen(self.HEUTE, 0, 0, "krank", ""),
                          lambda: (self.db.tag_setzen(self.HEUTE, 0, 0, "", ""), self.db.jahr_setzen(2027, 30, [self.HEUTE]))):
            schreiben()
            self.assertIsNone(self.prognose())


if __name__ == "__main__":
    unittest.main()
