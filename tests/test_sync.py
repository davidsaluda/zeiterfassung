# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Synchronisierung zwischen Geräten (sync.py): Änderungsprotokoll, Zusammenführen, Konflikte, Löschen, gleiche Zeit, Jahreswechsel, Dateien im Ziel.
Alle Daten sind erfunden, die Passwörter stehen nur für diese Tests hier."""
import json
import os
import random
import sys
import sqlite3
import tempfile
import threading
import unittest
from unittest import mock
from datetime import date, datetime, timedelta, timezone

from daten import sync
from daten import konfig
import pruefdaten
import server
from daten import sicherung
from daten.profil_buero_homeoffice import NAME as BUERO_HOMEOFFICE                # Namen der mitgelieferten Profile stehen nur in ihren Dateien
from daten.profil_nur_buero import NAME as NUR_BUERO
from daten.db import ALT, Db, pruefe_sicherung
from kern.regeln import Abschnitt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_sync“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen

PASSWORT = "Sync-Test-2033"
T0 = datetime(2033, 5, 2, 8, 0, 0, tzinfo=timezone.utc)
MO, DI, MI = date(2033, 5, 2), date(2033, 5, 3), date(2033, 5, 4)


class Geraete(unittest.TestCase):
    """Zwei oder drei Datenbanken mit eigener Kennung und stellbarer Uhr."""

    def setUp(self):
        """Legt drei Geräte a, b und c mit gemeinsamer Test-Uhr an."""
        self.t = tempfile.TemporaryDirectory()
        self.uhr = T0
        self.a, self.b, self.c = (self.neu(n) for n in "abc")

    def tearDown(self):
        """Setzt die Einstellungen zurück und entfernt den Temp-Ordner."""
        konfig.zuruecksetzen()
        self.t.cleanup()

    def neu(self, name):
        """Liefert eine frische Datenbank für das Gerät mit eigener Kennung und der Test-Uhr."""
        db = frisch(os.path.join(self.t.name, name, "zeiterfassung.db"), name * 16)
        db.uhr = lambda: self.uhr
        return db

    def weiter(self, minuten=1):
        """Stellt die Test-Uhr um die Minuten weiter."""
        self.uhr += timedelta(minutes=minuten)

    def holen(self, nach, von):
        """„nach“ liest den Stand von „von“ (wie über die Datei im Cloud-Ordner)."""
        return sync.zusammenfuehren(nach, sync.paket_lesen(sync.paket(von)))

    def tag(self, db, d):
        """Liefert den Tag zum Datum oder None."""
        return next((t for t in db.tage(d.year) if t.datum == d), None)

    def inhalt(self, db):
        """Liefert die Werte aller Sätze der Datenbank je Schlüssel."""
        return {k: s["wert"] for k, s in db.saetze().items()}


class Protokoll(Geraete):
    """Prüft, dass jede Änderung und jede Einstellung für die Synchronisierung vermerkt wird und alte Datenbanken vor der Umstellung gesichert werden."""
    def test_jede_aenderung_wird_vermerkt(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        s = self.a.saetze()[("tag", "2033-05-02")]
        self.assertEqual((s["zeit"], s["geraet"], s["fassung"], s["geloescht"]), ("2033-05-02T08:00:00+00:00", "a" * 16, {"a" * 16: 1}, False))
        self.weiter()
        self.a.tag_setzen(MO, 0, 240, "", "halber Tag")
        self.assertEqual(self.a.saetze()[("tag", "2033-05-02")]["fassung"], {"a" * 16: 2})
        self.a.tag_setzen(MO, 0, 0, "", "")                                     # Löschen bleibt als Markierung
        s = self.a.saetze()[("tag", "2033-05-02")]
        self.assertEqual((s["wert"], s["geloescht"], s["fassung"]), (None, True, {"a" * 16: 3}))
        self.a.tag_setzen(DI, 0, 0, "", "")                                     # nie da gewesen: keine Markierung
        self.assertNotIn(("tag", "2033-05-03"), self.a.saetze())

    def test_einstellungen_werden_vermerkt(self):
        self.a.jahr_setzen(2033, 28, [date(2033, 5, 27)])
        self.a.uebertrag_setzen(2033, 3)
        self.a.konto_setzen(2031, 5)
        self.a.meta_setzen("gleitzeit_start_min", 90)
        self.a.meta_setzen("irgendwas_lokales", "x")
        self.a.abschnitt_speichern(Abschnitt(date(2033, 1, 1), date(2033, 6, 30), 20.0, "elternteilzeit", "Mo,Di,Mi"))
        s = self.a.saetze()
        self.assertEqual(s[("jahr", "2033")]["wert"], {"anspruch": 28.0, "eigene_frei": [{"datum": "2033-05-27", "name": ""}], "uebertrag": 3.0})   # Format 5: freie Tage als Objekte (R4b)
        self.assertEqual(s[("jahr", "2033")]["fassung"], {"a" * 16: 2})
        self.assertEqual(s[("konto", "2031")]["wert"], {"tage": 5.0})
        self.assertEqual(s[("meta", "gleitzeit_start_min")]["wert"], {"v": "90"})
        self.assertNotIn(("meta", "irgendwas_lokales"), s)                      # nur bekannte Einstellungen wandern mit
        self.assertEqual(s[("abschnitte", "alle")]["wert"]["liste"], [{"von": "2033-01-01", "bis": "2033-06-30", "wochenstunden": 20.0, "art": "elternteilzeit", "arbeitstage": "Mo,Di,Mi", "tagesminuten": ""}])   # Format 5: Stunden je Tag (R4)
        self.a.konto_setzen(2031, 0)
        self.assertTrue(self.a.saetze()[("konto", "2031")]["geloescht"])

    def test_eintraege_von_frueher_ohne_vermerk(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        con = sqlite3.connect(self.a.pfad)
        con.execute("DELETE FROM stand")
        con.commit()
        con.close()
        self.a._geaendert()
        s = self.a.saetze()[("tag", "2033-05-02")]
        self.assertEqual((s["zeit"], s["geraet"], s["fassung"]), ("", "", {ALT: 1}))
        self.a.tag_setzen(MO, 420, 0, "", "")
        self.assertEqual(self.a.saetze()[("tag", "2033-05-02")]["fassung"], {ALT: 1, "a" * 16: 1})

    def test_alte_datenbank_wird_vor_der_umstellung_gesichert(self):
        ordner = os.path.join(self.t.name, "alt")
        os.makedirs(ordner)
        pfad = os.path.join(ordner, "zeiterfassung.db")
        con = sqlite3.connect(pfad)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '',"
                          " konto INTEGER NOT NULL DEFAULT 0); CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL); INSERT INTO tag (datum, ho) VALUES ('2033-05-02', 480);")
        con.commit()
        con.close()
        db = Db(pfad, "d" * 16)
        kopien = os.listdir(os.path.join(ordner, "sicherung"))
        self.assertEqual(len(kopien), 1)
        self.assertRegex(kopien[0], r"^vor-umstellung-\d{4}-\d\d-\d\d_\d{6}\.db$")
        con = sqlite3.connect(os.path.join(ordner, "sicherung", kopien[0]))
        self.assertEqual(con.execute("SELECT name FROM sqlite_master WHERE name='stand'").fetchall(), [])     # die Kopie ist der Stand davor
        con.close()
        self.assertEqual(self.tag(db, MO).ho, 480)
        Db(pfad, "d" * 16)                                                      # zweiter Start: keine weitere Kopie
        self.assertEqual(len(os.listdir(os.path.join(ordner, "sicherung"))), 1)
        self.assertFalse(os.path.isdir(os.path.join(self.t.name, "a", "sicherung")))             # neue, leere Datenbank: nichts zu sichern


class Zusammenfuehren(Geraete):
    """Prüft das Zusammenführen beim Synchronisieren: neuere Änderung gewinnt, Konflikte, Löschen, gleiche Zeit und Jahreswechsel."""
    def test_fassungen_vergleichen(self):
        self.assertEqual(sync.vergleichen({"a": 1}, {"a": 1}), "gleich")
        self.assertEqual(sync.vergleichen({"a": 2}, {"a": 1}), "a")
        self.assertEqual(sync.vergleichen({"a": 1}, {"a": 1, "b": 1}), "b")
        self.assertEqual(sync.vergleichen({"a": 2}, {"a": 1, "b": 1}), "getrennt")
        self.assertEqual(sync.vergleichen({}, {"a": 1}), "b")
        self.assertEqual(sync.vereinen({"a": 2, "c": 1}, {"a": 1, "b": 4}), {"a": 2, "b": 4, "c": 1})

    def test_neuere_aenderung_gewinnt(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.assertEqual(self.holen(self.b, self.a), {"uebernommen": 1, "konflikte": 0, "gleich": 0, "uebersprungen": 0})
        self.assertEqual(self.tag(self.b, MO).ho, 480)
        self.weiter()
        self.b.tag_setzen(MO, 0, 450, "", "doch im Büro")                       # B kennt den Stand von A und ändert ihn
        self.assertEqual(self.holen(self.a, self.b), {"uebernommen": 1, "konflikte": 0, "gleich": 0, "uebersprungen": 0})
        self.assertEqual((self.tag(self.a, MO).ho, self.tag(self.a, MO).dst), (0, 450))
        self.assertEqual(self.holen(self.b, self.a), {"uebernommen": 0, "konflikte": 0, "gleich": 1, "uebersprungen": 0})
        self.assertEqual(self.a.konflikte(), {})
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.b))

    def test_gleicher_inhalt_eigene_fassung_neuer_schreibt_nichts(self):
        """F22: Kennt der eigene Eintrag schon alles (Lage „a“) und ist der Inhalt gleich, gibt es nichts zusammenzulegen:
        keine Sicherung vor dem Synchronisieren, kein Schreibvorgang (etwa nach einem Wiederherstellen, das jede Fassung anhebt)."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.holen(self.b, self.a)
        self.weiter()
        self.a.tag_setzen(MO, 300, 0, "", "")
        self.weiter()
        self.a.tag_setzen(MO, 480, 0, "", "")                                   # wieder wie bei B, aber mit höherer Fassung
        gen, aufrufe = self.a.gen, []
        ergebnis = sync.zusammenfuehren(self.a, sync.paket_lesen(sync.paket(self.b)), vorher=lambda: aufrufe.append(1))
        self.assertEqual(ergebnis, {"uebernommen": 0, "konflikte": 0, "gleich": 1, "uebersprungen": 0})
        self.assertEqual((aufrufe, self.a.gen), ([], gen))

    def test_alter_stand_ueberschreibt_nichts(self):
        """Auch wenn die Uhr des anderen Geräts falsch geht: Ein Stand, den dieses Gerät schon kennt, gewinnt nie gegen die spätere Änderung."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.holen(self.b, self.a)
        alt = sync.paket(self.b)                                            # B sichert seinen Stand weg …
        self.uhr -= timedelta(days=30)                                          # … die Uhr von A geht einen Monat nach
        self.a.tag_setzen(MO, 300, 0, "", "")
        self.assertEqual(sync.zusammenfuehren(self.a, sync.paket_lesen(alt))["uebernommen"], 0)
        self.assertEqual(self.tag(self.a, MO).ho, 300)
        self.assertEqual(self.holen(self.b, self.a)["uebernommen"], 1)          # und B übernimmt sie, obwohl ihre Uhrzeit älter ist
        self.assertEqual(self.tag(self.b, MO).ho, 300)

    def test_konfliktliste_ohne_konflikt_liest_keine_saetze(self):
        """Ohne offenen Konflikt bleibt die Liste leer, ohne alle Sätze zu lesen: Übersicht und Sync-Seite fragen sie bei jedem Aufruf
        (mit 5 Jahren 20 bis 45 ms je Aufruf, Messung 22.11.2026)."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.a.saetze = lambda: self.fail("alle Sätze gelesen")
        self.assertEqual(sync.konfliktliste(self.a), [])

    def test_konflikt_wird_nie_still_ueberschrieben(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.holen(self.b, self.a)
        self.weiter()
        self.a.tag_setzen(MO, 0, 0, "urlaub", "")
        self.weiter()
        self.b.tag_setzen(MO, 240, 240, "", "geteilt")                          # beide ändern denselben Tag, ohne voneinander zu wissen
        self.assertEqual(self.holen(self.a, self.b), {"uebernommen": 0, "konflikte": 1, "gleich": 0, "uebersprungen": 0})
        self.assertEqual(self.tag(self.a, MO).art, "urlaub")                    # der eigene Eintrag bleibt
        liste = sync.konfliktliste(self.a)
        self.assertEqual(len(liste), 1)
        k = liste[0]
        self.assertEqual((k["art"], k["schluessel"], k["titel"]), ("tag", "2033-05-02", "Mo 02.05.2033"))
        self.assertEqual((k["hier"]["text"], k["dort"]["text"], k["neuer"]), ("Erholungsurlaub", "Homeoffice 04:00, Büro 04:00, Notiz „geteilt“", "dort"))
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 1)            # noch einmal synchronisieren ändert daran nichts
        self.assertEqual(self.tag(self.a, MO).art, "urlaub")
        self.weiter()
        sync.entscheiden(self.a, "tag", "2033-05-02", sync.DORT)
        self.assertEqual((self.tag(self.a, MO).ho, self.tag(self.a, MO).notiz), (240, "geteilt"))
        self.assertEqual(self.a.konflikte(), {})
        self.assertEqual(self.holen(self.b, self.a), {"uebernommen": 0, "konflikte": 0, "gleich": 1, "uebersprungen": 0})
        self.assertEqual(self.holen(self.a, self.b), {"uebernommen": 0, "konflikte": 0, "gleich": 1, "uebersprungen": 0})
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.b))
        with self.assertRaises(sync.SyncFehler):
            sync.entscheiden(self.a, "tag", "2033-05-02", sync.HIER)    # erledigt

    def test_entscheidung_fuer_dieses_geraet_setzt_sich_durch(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.holen(self.b, self.a)
        self.weiter()
        self.a.tag_setzen(MO, 300, 0, "", "")
        self.b.tag_setzen(MO, 0, 300, "", "")
        self.holen(self.a, self.b)
        self.holen(self.b, self.a)
        self.assertEqual((len(self.a.konflikte()), len(self.b.konflikte())), (1, 1))             # beide Geräte zeigen den Konflikt
        with self.assertRaises(sync.SyncFehler):
            sync.entscheiden(self.a, "tag", "2033-05-02", "egal")
        sync.entscheiden(self.a, "tag", "2033-05-02", sync.HIER)
        self.assertEqual(self.holen(self.b, self.a)["uebernommen"], 1)
        self.assertEqual((self.tag(self.b, MO).ho, self.b.konflikte()), (300, {}))               # auf B ist er damit auch erledigt

    def test_loeschen(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.a.tag_setzen(DI, 480, 0, "", "")
        self.holen(self.b, self.a)
        self.weiter()
        self.a.tag_setzen(MO, 0, 0, "", "")
        self.assertEqual(self.holen(self.b, self.a)["uebernommen"], 1)
        self.assertIsNone(self.tag(self.b, MO))                                 # gelöscht kommt an …
        self.assertEqual(self.holen(self.a, self.b)["uebernommen"], 0)
        self.assertIsNone(self.tag(self.a, MO))                                 # … und kommt nicht zurück
        self.weiter()
        self.a.tag_setzen(DI, 0, 0, "", "")                                     # A löscht, B ändert denselben Tag: Konflikt
        self.b.tag_setzen(DI, 420, 0, "", "")
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 1)
        self.assertEqual(self.tag(self.b, DI).ho, 420)
        self.assertEqual(sync.konfliktliste(self.b)[0]["dort"]["text"], "kein Eintrag (gelöscht)")
        sync.entscheiden(self.b, "tag", "2033-05-03", sync.DORT)
        self.assertIsNone(self.tag(self.b, DI))
        self.weiter()
        self.b.tag_setzen(MO, 480, 0, "", "neu angelegt")                       # nach dem Löschen neu anlegen: gewinnt als spätere Änderung
        self.assertEqual(self.holen(self.a, self.b)["uebernommen"], 1)
        self.assertEqual(self.tag(self.a, MO).notiz, "neu angelegt")

    def test_gleiche_zeit(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.b.tag_setzen(MO, 480, 0, "", "")                                   # gleiche Sekunde, gleicher Inhalt: kein Konflikt
        self.a.tag_setzen(DI, 480, 0, "", "")
        self.b.tag_setzen(DI, 0, 480, "", "")                                   # gleiche Sekunde, verschiedener Inhalt: Konflikt ohne Vorschlag
        self.assertEqual(self.holen(self.a, self.b), {"uebernommen": 0, "konflikte": 1, "gleich": 1, "uebersprungen": 0})
        k = sync.konfliktliste(self.a)[0]
        self.assertEqual((k["schluessel"], k["neuer"]), ("2033-05-03", ""))
        self.assertEqual(self.tag(self.a, DI).ho, 480)
        self.assertEqual(self.a.saetze()[("tag", "2033-05-02")]["fassung"], {"a" * 16: 1, "b" * 16: 1})

    def test_zeit_mit_anderem_versatz_zaehlt_als_zeitpunkt(self):
        """Ein fremdes Gerät darf seine Satz-Zeit mit anderem Versatz schreiben: Welche Fassung neuer ist, entscheidet der Zeitpunkt, nicht der Text
        (11:30+02:00 ist vor 10:00+00:00)."""
        self.uhr = T0 + timedelta(hours=2)
        self.b.uhr = lambda: datetime(2033, 5, 2, 11, 30, tzinfo=timezone(timedelta(hours=2)))
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.b.tag_setzen(MO, 480, 0, "", "")                                   # gleicher Inhalt, getrennt: der neuere Vermerk bleibt
        self.a.tag_setzen(DI, 480, 0, "", "")
        self.b.tag_setzen(DI, 0, 480, "", "")                                   # verschiedener Inhalt: Vorschlag „hier“
        self.holen(self.a, self.b)
        self.assertEqual(self.a.saetze()[("tag", "2033-05-02")]["zeit"], "2033-05-02T10:00:00+00:00")
        self.assertEqual(sync.konfliktliste(self.a)[0]["neuer"], sync.HIER)

    def test_jahreswechsel(self):
        silvester, neujahr = date(2032, 12, 31), date(2033, 1, 1)
        self.a.jahr_setzen(2032, 30, [])
        self.holen(self.b, self.a)
        self.weiter()
        self.a.tag_setzen(silvester, 0, 0, "urlaub", "")
        self.a.jahr_setzen(2033, 30, [date(2033, 1, 3)])
        self.b.tag_setzen(neujahr + timedelta(days=2), 480, 0, "", "")
        self.b.uebertrag_setzen(2032, 4)
        self.holen(self.a, self.b)
        self.holen(self.b, self.a)
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.b))
        self.assertEqual((self.a.konflikte(), self.b.konflikte()), ({}, {}))
        self.assertEqual(self.tag(self.b, silvester).art, "urlaub")
        self.assertEqual(self.a.jahr_einstellung(2032)["uebertrag"], 4.0)
        self.assertEqual(self.b.jahr_einstellung(2033)["eigene_frei"], [date(2033, 1, 3)])

    def test_rechenwerte_werden_neu_berechnet(self):
        """Der Prüfdatensatz wandert von A nach B. B rechnet alles selbst: dieselben 37 Werte wie von Hand."""
        pruefdaten.befuellen(self.a)
        r = self.holen(self.b, self.a)
        self.assertEqual(r["konflikte"], 0)
        self.assertGreater(r["uebernommen"], 30)
        konfig.laden(self.b)
        self.assertEqual(pruefdaten.abweichungen(self.b), [])
        self.assertNotIn(b"quote", sync.paket(self.a))                      # übertragen werden nur Eingaben

    def test_sync_neue_arten(self):
        """N2 (R5): Kind krank am Di 29.02.2028 (Schaltjahr) und Sonderurlaub am Di 30.12.2031 (vor dem Jahreswechsel) wandern über die Sync-Datei."""
        self.a.tag_setzen(date(2028, 2, 29), 0, 0, "kind_krank", "")
        self.a.tag_setzen(date(2031, 12, 30), 0, 0, "sonderurlaub_tag", "")
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self.assertEqual([(t.datum, t.art) for t in self.b.tage_alle()],
                         [(date(2028, 2, 29), "kind_krank"), (date(2031, 12, 30), "sonderurlaub_tag")])

    def test_sync_regeln_feiertage(self):
        """N3 (R4b): eigener jährlicher Feiertag „12-30“ und abgewählter Fronleichnam ab 2027 wandern mit den Regeln; vor 2027 bleibt alles wie vorher."""
        konfig.aendern({"feiertage_eigen": [["12-30", "Betriebsruhe"]], "feiertage_aus": ["Fronleichnam"]}, "ab_datum_folgend", "2027-01-01")
        konfig.speichern(self.a)
        konfig.zuruecksetzen()
        self.holen(self.b, self.a)
        konfig.laden(self.b)
        w, vorher = konfig.fuer(date(2027, 5, 27)), konfig.fuer(date(2026, 12, 31))
        self.assertEqual((w["feiertage_eigen"], w["feiertage_aus"]), ([["12-30", "Betriebsruhe"]], ["Fronleichnam"]))
        self.assertEqual((vorher["feiertage_eigen"], vorher["feiertage_aus"]), ([], []))

    def test_alte_notiz_vorlagen_still_ignoriert(self):
        """Die Regel notiz_vorlagen gibt es seit 26.11.2026 nicht mehr. Ein Gerät alter Version schickt sie im Satz „konfig“ weiter mit:
        Die Synchronisierung gelingt, die übrigen Regeln kommen an, die Liste wird nicht übernommen."""
        konfig.aendern({"wochenstunden": 30}, "ueberall")
        konfig.speichern(self.a)
        stand = json.loads(self.a.meta_lesen("konfig"))
        for v in stand["versionen"]:
            v["werte"]["notiz_vorlagen"] = ["Arzttermin"]
        self.a.meta_setzen("konfig", json.dumps(stand))
        konfig.zuruecksetzen()
        self.holen(self.b, self.a)
        konfig.laden(self.b)
        self.assertEqual(konfig.CFG["wochenstunden"], 30.0)
        self.assertNotIn("notiz_vorlagen", konfig.CFG)

    def test_einstellungen_und_abschnitte(self):
        self.a.abschnitt_speichern(Abschnitt(date(2033, 1, 1), date(2033, 6, 30), 20.0, "elternteilzeit", "Mo,Di,Mi"))
        self.a.konto_setzen(2031, 5)
        self.a.meta_setzen("gleitzeit_start_min", -75)
        self.holen(self.b, self.a)
        self.assertEqual([(x.von, x.wochenstunden, x.art) for x in self.b.abschnitte()], [(date(2033, 1, 1), 20.0, "elternteilzeit")])
        self.assertEqual((self.b.konten()[0].tage, self.b.meta_lesen("gleitzeit_start_min")), (5.0, "-75"))
        self.weiter()
        self.a.meta_setzen("gleitzeit_start_min", 30)
        self.b.meta_setzen("gleitzeit_start_min", 60)
        self.b.abschnitt_loeschen(self.b.abschnitte()[0].id)
        r = self.holen(self.a, self.b)
        self.assertEqual((r["uebernommen"], r["konflikte"]), (1, 1))
        self.assertEqual(self.a.abschnitte(), [])
        k = sync.konfliktliste(self.a)[0]
        self.assertEqual((k["titel"], k["hier"]["text"], k["dort"]["text"]), ("Startstand Gleitzeit", "00:30", "01:00"))
        self.assertEqual(sync.alle_entscheiden(self.a, sync.DORT), 1)
        self.assertEqual(self.a.meta_lesen("gleitzeit_start_min"), "60")

    def test_alle_entscheiden_liest_einmal(self):
        """Fund 13: Alle Konflikte auf einmal lesen die Sätze einmal und laden die Regeln einmal (nicht je Konflikt). Das Ergebnis bleibt:
        Die Wahl gilt, und nach dem nächsten Synchronisieren sind beide Geräte gleich und ohne Konflikt."""
        tage = (MO, DI, MI)
        for d in tage:
            self.a.tag_setzen(d, 480, 0, "", "")
        self.holen(self.b, self.a)
        self.weiter()
        for d in tage:
            self.a.tag_setzen(d, 300, 0, "", "")
            self.b.tag_setzen(d, 0, 300, "", "von B")
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 3)
        with mock.patch.object(self.a, "saetze", wraps=self.a.saetze) as saetze, \
                mock.patch.object(sync.konfig, "laden", wraps=sync.konfig.laden) as laden:
            self.assertEqual(sync.alle_entscheiden(self.a, sync.DORT), 3)
        self.assertEqual((saetze.call_count, laden.call_count), (1, 1))
        self.assertEqual([(self.tag(self.a, d).dst, self.tag(self.a, d).notiz) for d in tage], [(300, "von B")] * 3)
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.b))

    def test_drei_geraete(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.holen(self.b, self.a)
        self.holen(self.c, self.a)
        self.weiter()
        self.b.tag_setzen(MO, 300, 0, "", "")
        self.weiter()
        self.c.tag_setzen(MO, 0, 300, "", "")
        self.assertEqual(self.holen(self.a, self.b)["uebernommen"], 1)
        self.assertEqual(self.holen(self.a, self.c)["konflikte"], 1)            # C kannte die Änderung von B nicht: nicht still überschreiben
        self.assertEqual(self.tag(self.a, MO).ho, 300)
        self.b.tag_setzen(DI, 480, 0, "", "")                                   # A reicht weiter, was es von B hat
        self.holen(self.a, self.b)
        self.holen(self.c, self.a)
        self.assertEqual(self.tag(self.c, DI).ho, 480)

    def test_frueher_ohne_protokoll(self):
        """Zwei Geräte aus derselben alten Sicherung (noch ohne Vermerke): nichts zu tun. Erst eine Änderung wandert."""
        for db in (self.a, self.b):
            db.tag_setzen(MO, 480, 0, "", "")
            db.tag_setzen(DI, 480, 0, "", "")
        self.b.tag_setzen(MI, 100, 0, "", "nur auf B")
        self.a.tag_setzen(MI, 200, 0, "", "nur auf A")
        for db in (self.a, self.b):
            con = sqlite3.connect(db.pfad)
            con.execute("DELETE FROM stand")
            con.commit()
            con.close()
            db._geaendert()
        self.assertEqual(self.holen(self.a, self.b), {"uebernommen": 0, "konflikte": 1, "gleich": 2, "uebersprungen": 0})       # verschiedener Altbestand: fragen statt raten
        self.assertEqual(self.tag(self.a, MI).ho, 200)
        self.weiter()
        self.b.tag_setzen(MO, 0, 0, "krank", "")
        self.assertEqual(self.holen(self.a, self.b)["uebernommen"], 1)
        self.assertEqual(self.tag(self.a, MO).art, "krank")

    def test_zufall_alle_geraete_gleich(self):
        """Zufällige Änderungen auf drei Geräten, zufällige Synchronisierungen, Konflikte zufällig entschieden: Am Ende haben alle denselben Stand."""
        zufall = random.Random(20261115)
        geraete = [self.a, self.b, self.c]
        tage = [date(2032, 12, 28) + timedelta(days=i) for i in range(10)]
        for runde in range(300):
            self.weiter(zufall.choice((0, 0, 1, 7)))
            db = zufall.choice(geraete)
            wurf = zufall.random()
            if wurf < 0.5:
                db.tag_setzen(zufall.choice(tage), zufall.choice((0, 0, 240, 480)), zufall.choice((0, 0, 300)), zufall.choice(("", "", "urlaub", "krank")), zufall.choice(("", "x")))
            elif wurf < 0.6:
                db.meta_setzen("gleitzeit_start_min", zufall.randint(-90, 90))
            elif wurf < 0.65:
                db.konto_setzen(zufall.choice((2030, 2031)), zufall.choice((0, 3, 5)))
            elif wurf < 0.9:
                self.holen(db, zufall.choice([g for g in geraete if g is not db]))
            else:
                sync.alle_entscheiden(db, zufall.choice((sync.HIER, sync.DORT)))
        for runde in range(8):                                                  # zum Schluss: alle synchronisieren, A entscheidet offene Konflikte
            for nach in geraete:
                for von in geraete:
                    if von is not nach:
                        self.holen(nach, von)
            if not any(g.konflikte() for g in geraete):
                break
            self.weiter()
            sync.alle_entscheiden(self.a, sync.HIER)
        self.assertLess(runde, 7)
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.b))
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.c))
        self.assertEqual([g.konflikte() for g in geraete], [{}, {}, {}])
        self.assertEqual({k: s["fassung"] for k, s in self.a.saetze().items()}, {k: s["fassung"] for k, s in self.c.saetze().items()})


class Eingang(Geraete):
    """Was aus der Datei eines anderen Geräts kommt, wird geprüft wie eine Eingabe; eine ungültige Datei ändert nichts."""

    def satz(self, **anders):
        """Liefert einen Sync-Satz für einen Tag von Gerät b, einzelne Felder überschreibbar."""
        s = {"art": "tag", "schluessel": "2033-05-02", "zeit": "2033-05-02T08:00:00+00:00", "geraet": "b" * 16, "fassung": {"b" * 16: 1},
             "wert": {"ho": 480, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0}}
        s.update(anders)
        return s

    def datei(self, *saetze, **kopf):
        """Liefert eine Sync-Datei von Gerät b mit den Sätzen als JSON-Bytes."""
        return json.dumps({"format": 1, "geraet": "b" * 16, "saetze": list(saetze), **kopf}).encode()

    def wert(self, **anders):
        """Liefert den Tageswert eines Satzes, einzelne Felder überschreibbar."""
        return {**self.satz()["wert"], **anders}

    def test_gueltige_datei(self):
        self.assertEqual(sync.zusammenfuehren(self.a, sync.paket_lesen(self.datei(self.satz())))["uebernommen"], 1)
        self.assertEqual(self.tag(self.a, MO).ho, 480)

    def test_ungueltige_eintraege(self):
        falsch = [self.satz(art="stempel"), self.satz(art="sqlite_master"), self.satz(schluessel="2033-5-2"), self.satz(schluessel="1969-12-31"), self.satz(schluessel="2201-01-01"),
                  self.satz(schluessel="2033-02-30"), self.satz(schluessel="../../x"), self.satz(wert=self.wert(ho=-1)), self.satz(wert=self.wert(ho=1441)), self.satz(wert=self.wert(ho=1000, dst=441)), self.satz(wert=self.wert(ho="480")),
                  self.satz(wert=self.wert(ho=True)), self.satz(wert=self.wert(art="ferien")), self.satz(wert=self.wert(notiz=7)),
                  self.satz(wert=self.wert(notiz="x" * 301)), self.satz(wert=self.wert(konto=5)), self.satz(wert=self.wert(attest="morgen")), self.satz(wert=self.wert(freigabe=2)),
                  self.satz(wert={"ho": 480}), self.satz(wert=self.wert(extra=1)), self.satz(wert="x"), self.satz(fassung={}), self.satz(fassung={"b" * 16: 0}), self.satz(fassung={"B!": 1}),
                  self.satz(fassung={"b" * 16: 1.5}), self.satz(zeit="gestern"), self.satz(geraet="<script>"), self.satz(extra=1),
                  self.satz(art="jahr", schluessel="2033", wert={"anspruch": 9999, "eigene_frei": [], "uebertrag": None}),
                  self.satz(art="jahr", schluessel="2033", wert={"anspruch": 30, "eigene_frei": ["x"], "uebertrag": None}),
                  self.satz(art="jahr", schluessel="03", wert={"anspruch": 30, "eigene_frei": [], "uebertrag": None}),
                  self.satz(art="konto", schluessel="2031", wert={"tage": float("nan")}), self.satz(art="konto", schluessel="2031", wert={"tage": -1}),
                  self.satz(art="meta", schluessel="unbekannt", wert={"v": "1"}), self.satz(art="meta", schluessel="gleitzeit_start_min", wert={"v": "viel"}),
                  self.satz(art="meta", schluessel="familientage_2033", wert={"v": "2"}), self.satz(art="meta", schluessel="buero_pro_woche", wert={"v": "9"}), self.satz(art="meta", schluessel="buero_pro_woche_monat", wert={"v": "6"}),
                  self.satz(art="meta", schluessel="konfig", wert={"v": "kein json"}), self.satz(art="meta", schluessel="unbekannt", wert=None),
                  self.satz(art="abschnitte", schluessel="alle", wert={"liste": [{"von": "2033-02-01", "bis": "2033-01-01", "wochenstunden": 20, "art": "normal", "arbeitstage": "Mo"}]}),
                  self.satz(art="abschnitte", schluessel="alle", wert={"liste": [{"von": "2033-01-01", "bis": "2033-02-01", "wochenstunden": 99, "art": "normal", "arbeitstage": "Mo"}]}),
                  self.satz(art="abschnitte", schluessel="alle", wert={"liste": [{"von": "2033-01-01", "bis": "2033-02-01", "wochenstunden": 20, "art": "sonst", "arbeitstage": "Mo"}]}),
                  self.satz(art="abschnitte", schluessel="alle", wert={"liste": [{"von": "2033-01-01", "bis": "2033-02-01", "wochenstunden": 20, "art": "normal", "arbeitstage": "So"}]}),
                  self.satz(art="abschnitte", schluessel="andere", wert={"liste": []}), "kein Eintrag", None]
        for s in falsch:
            with self.assertRaises(sync.SyncFehler, msg=json.dumps(s)[:200]) as f:
                sync.paket_lesen(self.datei(self.satz(schluessel="2033-05-03"), s))         # ein guter und ein schlechter Eintrag: nichts wird übernommen
            self.assertEqual(str(f.exception), sync.UNGUELTIG)
        self.assertEqual(self.a.saetze(), {})

    def test_doppelte_arbeitstage_werden_still_entfernt(self):
        """Alte Bestände mit „Mo,Mo“ bleiben syncbar: Der doppelte Tag fällt weg, der Datensatz wird übernommen (die Route lehnt weiter ab)."""
        fremd = sync.paket_lesen(self.datei(self.satz(art="abschnitte", schluessel="alle", wert={"liste": [
            {"von": "2033-01-01", "bis": "2033-02-01", "wochenstunden": 20, "art": "normal", "arbeitstage": "Di,Mo,Di"}]})))
        self.assertEqual(fremd[("abschnitte", "alle")]["wert"]["liste"][0]["arbeitstage"], "Di,Mo")

    def test_zaehlen_bei_beschaedigter_geraetedatei_wie_ohne_zaehlung(self):
        # Eine von Hand oder durch einen Fehler beschädigte geraet.json darf die Sync-Seite nicht dauerhaft mit 500 sperren.
        for zaehlung in ([], 3, "x", None, {"z": 7}, {"z": {"aktiv": 5, "weg": "ab"}}, {"z": {"aktiv": [[1], 2]}}):
            self.assertEqual(sync.zaehlen({"abgleich_zaehlung": zaehlung}), (set(), set()), repr(zaehlung))
        self.assertEqual(sync.zaehlen({"abgleich_zaehlung": {"z": {"aktiv": ["a"], "weg": 5}, "y": {"weg": ["b"]}}}), ({"a"}, {"b"}))

    def test_steuerzeichen_in_notizen_werden_bereinigt(self):
        # Aus dem Import können Anmerkungen mit Zeilenumbruch stammen. Sie dürfen den Sync nicht blockieren, kommen aber ohne Steuerzeichen an (wie bei der Eingabe).
        fremd = sync.paket_lesen(self.datei(self.satz(wert=self.wert(notiz="Faschingsdienstag\nNur 06.00-12.00 Uhr")),
                                                self.satz(schluessel="2033-05-03", wert=self.wert(notiz="a\x00b\x7f"))))
        self.assertEqual(fremd[("tag", "2033-05-02")]["wert"]["notiz"], "Faschingsdienstag Nur 06.00-12.00 Uhr")
        self.assertEqual(fremd[("tag", "2033-05-03")]["wert"]["notiz"], "a b")

    def test_bidi_zeichen_eines_aelteren_geraets_werden_bereinigt(self):
        # Ältere Fassungen ließen Bidi-Zeichen in Notizen zu: Ihre Datei bleibt gültig, die Zeichen kommen nicht an.
        fremd = sync.paket_lesen(self.datei(self.satz(wert=self.wert(notiz="Dienst\u202ereise\u2066"))))
        self.assertEqual(fremd[("tag", "2033-05-02")]["wert"]["notiz"], "Dienst reise")

    def test_alte_notizen_mit_steuerzeichen_werden_beim_start_bereinigt(self):
        self.a.tag_setzen(MO, 0, 600, "", "ohne Umbruch")
        self.a.tag_setzen(DI, 0, 600, "", "vorher")
        c = sqlite3.connect(self.a.pfad)                                                  # so kamen die Anmerkungen aus dem Import in die Datenbank
        with c:
            c.execute("UPDATE tag SET notiz=? WHERE datum=?", ("Faschingsdienstag\nNur 06.00-12.00 Uhr.", DI.isoformat()))
        c.close()
        fassung_vorher = self.a.saetze()[("tag", DI.isoformat())]["fassung"]
        a = self.neu("a")                                                                 # Neustart der App
        self.assertEqual(self.tag(a, DI).notiz, "Faschingsdienstag Nur 06.00-12.00 Uhr.")
        self.assertEqual(self.tag(a, MO).notiz, "ohne Umbruch")
        self.assertTrue(any(n.startswith("vor-umstellung-") for n in os.listdir(os.path.join(os.path.dirname(a.pfad), "sicherung"))))
        self.assertEqual(sync.vergleichen(a.saetze()[("tag", DI.isoformat())]["fassung"], fassung_vorher), "a")   # die anderen Geräte übernehmen die bereinigte Fassung
        sync.paket_lesen(sync.paket(a))                                           # die eigene Datei ist für die anderen Geräte gültig
        self.assertEqual(self.holen(self.b, a)["konflikte"], 0)

    def test_ungueltige_dateien(self):
        for roh in (b"", b"kein json", b"[]", b'{"format": 1}', b'{"format": "1", "saetze": []}', b'{"format": 0, "saetze": []}', b'{"format": true, "saetze": []}',
                    self.datei(self.satz(), self.satz()), b"\xff\xfe", b"[" * 100000):
            with self.assertRaises(sync.SyncFehler) as f:
                sync.paket_lesen(roh)
            self.assertEqual(str(f.exception), sync.UNGUELTIG, roh[:30])
        with self.assertRaises(sync.SyncFehler) as f:
            sync.paket_lesen(self.datei(format=sync.FORMAT + 1))
        self.assertEqual(str(f.exception), sync.ZU_NEU)

    def test_eigene_profile_wandern_mit(self):
        """Auftrag 18.11.2026: eigene Profile laufen über die Synchronisierung. Seitdem Format 2: Ein älteres Gerät meldet „bitte aktualisieren“,
        statt die Datei wegen des unbekannten Eintrags als ungültig zu verwerfen. Dateien im Format 1 lesen neue Geräte weiter.
        Format 3 seit dem Review 18.11.2026: je Profil ein Satz „profil:<Name>“; ein Gerät mit Format 2 (Sammelsatz) meldet so „bitte aktualisieren“.
        Format 4 seit 18.11.2026: Annahme für den Monat (buero_pro_woche_monat). Format 5 seit Phase 2: neue Tag-Arten und Felder (rechenkern.md 0).
        Format 6 seit 23.11.2026: Unterschrift des Monatsnachweises (nachweis_ort, _datum, _zweite, _vorgesetzt); Release v20261122.1619 schreibt Format 5.
        Format 7 seit 23.11.2026: „Resturlaub behalten“ je Jahr (resturlaub_behalten_<Jahr>) und Kappung der Gleitzeit (Regeln gleitzeit_kappung, kappung_*, genehmigte Übernahme kappung_uebernahme_<Jahr>) und Zusatzurlaub (Regeln zusatzurlaub_art, zusatzurlaub_tage).
        Format 8 seit 25.11.2026: Einträge je Tag (eintraege_<Datum>); Release 20261125.0025 schreibt Format 7.
        Format 9 seit 29.11.2026: Regel elternzeit_kuerzen (Kürzung bei Elternzeit).
        Format 10 seit 01.12.2026: ignorierte Befunde von „Daten prüfen“ (pruefen_ignoriert_<Schlüssel>).
        Format 11 seit 02.12.2026: Pause von Hand ausdrücklich 0 je Eintrag (regeln.PAUSE_AUS). Format 12 seit 09.12.2026: Dienstbefreiung.
        Format 13 seit 16.12.2026: laufende Stempeluhr. Format 14 seit 26.12.2026: Urlaubsanspruch nach Regel (leer); nur eine Datei mit so einem Jahr trägt es."""
        self.assertEqual((sync.FORMAT, sync.FORMAT_OHNE_LEEREN_ANSPRUCH), (14, 13))
        self.assertEqual(json.loads(sync.paket(self.a))["format"], 13)
        for alt in (2, 3, 4, 5, 6, 7, 8):                                                    # Format 1 bis 3 bleiben lesbar
            self.assertEqual(sync.paket_lesen(self.datei(self.satz())), sync.paket_lesen(self.datei(self.satz(), format=alt)))
        konfig.profil_speichern(self.a, "Teilzeit", "#aa3300", "hell")
        self.holen(self.b, self.a)
        self.assertEqual([x["name"] for x in konfig.profile(self.b) if not x["fest"]], ["Teilzeit"])
        self.assertEqual([x for x in konfig.profile(self.b) if x["name"] == "Teilzeit"][0]["akzent"], "#aa3300")
        self.weiter()
        konfig.profil_loeschen(self.b, "Teilzeit")
        self.holen(self.a, self.b)
        self.assertEqual([x["name"] for x in konfig.profile(self.a) if not x["fest"]], [])      # auch das Löschen wandert mit
        konfig.profil_schalten(self.a, BUERO_HOMEOFFICE, False)
        self.assertNotIn(("meta", konfig.SCHALTER), self.a.saetze())                            # Ein/Aus bleibt je Gerät

    def profil_satz(self, name, v, **anders):
        """Liefert einen Sync-Satz für ein eigenes Profil."""
        return self.satz(art="meta", schluessel=konfig.PROFIL_VORSILBE + name, wert={"v": v}, **anders)

    def test_ungueltiges_profil_wird_nur_selbst_uebersprungen(self):
        """Review 18.11.2026 (Punkt 5): Ein ungültiges Profil (z. B. ein Wert, den erst eine neuere Version kennt) kippt nicht die ganze Datei;
        nur dieses Profil fehlt, das lokale bleibt unverändert, der Rest wird übernommen."""
        konfig.profil_speichern(self.a, "X")
        vorher = self.a.saetze()[("meta", "profil:X")]
        gut = json.dumps({"werte": {"wochenstunden": 39}, "akzent": "#112233", "farbe": "hell"})
        for falsch in ("kein json", "[]", json.dumps({"werte": {"ho_grenze": 500}}), json.dumps({"werte": {"ho_modus": "neu"}}),
                       json.dumps({"werte": {}, "akzent": "rot"}), json.dumps({"werte": {}, "farbe": "rosa"}), json.dumps({"akzent": ""}), "x" * 300_000):
            fremd = sync.paket_lesen(self.datei(self.satz(), self.profil_satz("X", falsch, fassung={"b" * 16: 5}), self.profil_satz("Y", gut)))
            self.assertEqual(set(fremd), {("tag", "2033-05-02"), ("meta", "profil:Y")}, falsch[:30])
        sync.zusammenfuehren(self.a, fremd)
        self.assertEqual(self.a.saetze()[("meta", "profil:X")], vorher)
        self.assertEqual(self.tag(self.a, MO).ho, 480)
        self.assertEqual({x["name"]: x["werte"]["wochenstunden"] for x in konfig.profile(self.a) if not x["fest"]}, {"X": 40.0, "Y": 39.0})

    def test_profil_mit_ungueltigem_namen_kippt_die_datei(self):
        for name in ("a<b", "", "x" * 41):
            with self.assertRaises(sync.SyncFehler, msg=name):
                sync.paket_lesen(self.datei(self.profil_satz(name, json.dumps({"werte": {}}))))
        with self.assertRaises(sync.SyncFehler):                         # doppelt bleibt doppelt, auch wenn ein Profil übersprungen wird
            sync.paket_lesen(self.datei(self.profil_satz("X", "kaputt"), self.profil_satz("Y", "{}"), self.profil_satz("Y", "{}")))

    def test_altes_sammel_profil_eines_geraets_von_heute_wird_ausgelassen(self):
        """Ein Gerät mit der Fassung vom 18.11.2026 (alle Profile in einem Satz „profile“): die Datei bleibt gültig, der Sammelsatz fällt weg."""
        alt = json.dumps({"X": {"werte": {}, "akzent": "", "farbe": ""}})
        fremd = sync.paket_lesen(self.datei(self.satz(), self.satz(art="meta", schluessel="profile", wert={"v": alt})))
        self.assertEqual(set(fremd), {("tag", "2033-05-02")})

    def test_geloeschte_eintraege_in_der_datei(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        fremd = sync.paket_lesen(self.datei(self.satz(wert=None, fassung={"a" * 16: 1, "b" * 16: 1}),
                                                self.satz(art="konto", schluessel="2031", wert=None), self.satz(art="meta", schluessel="buero_pro_woche", wert=None)))
        self.assertEqual(sync.zusammenfuehren(self.a, fremd)["uebernommen"], 3)
        self.assertIsNone(self.tag(self.a, MO))


    def test_annahme_monat_wird_abgeglichen(self):
        """Prognose je Karte (18.11.2026): die gemerkte Annahme des Monats reist von Gerät A nach B wie die des Jahres, auch „automatisch“ (leer)."""
        from kern import bericht
        fremd = sync.paket_lesen(self.datei(self.satz(art="meta", schluessel="buero_pro_woche_monat", wert={"v": "2"})))
        self.assertEqual(set(fremd), {("meta", "buero_pro_woche_monat")})
        self.a.meta_setzen("buero_pro_woche_monat", "2")
        self.holen(self.b, self.a)
        self.assertEqual((bericht.buero_rate(self.b, "monat"), bericht.buero_rate(self.b, "jahr")), (2.0, None))
        self.weiter()
        self.a.meta_setzen("buero_pro_woche_monat", "")
        self.holen(self.b, self.a)
        self.assertIsNone(bericht.buero_rate(self.b, "monat"))
        self.assertEqual(sync.inhalt_text("meta", "buero_pro_woche_monat", {"v": ""}), "automatisch")
        self.assertEqual(sync.inhalt_text("meta", "buero_pro_woche_monat", {"v": "2"}), "2")
        self.assertEqual({k: sync.META_NAMEN[k] for k in bericht.RATE_SCHLUESSEL.values()},
                         {"buero_pro_woche": "Büro-Tage pro Woche (Jahr)", "buero_pro_woche_monat": "Büro-Tage pro Woche (Monat)"})

    def test_geraet_mit_format_3_meldet_bitte_aktualisieren(self):
        """Ein Gerät mit Format 3 (vor der Annahme für den Monat) prüft das Format vor den Einträgen: Es meldet „bitte aktualisieren“ statt „ungültig“."""
        from unittest import mock
        self.a.meta_setzen("buero_pro_woche_monat", "2")
        datei = sync.paket(self.a)
        with mock.patch.object(sync, "FORMAT", 3), self.assertRaises(sync.SyncFehler) as f:
            sync.paket_lesen(datei)
        self.assertEqual(str(f.exception), sync.ZU_NEU)

class ProfileImSync(Geraete):
    """Review 18.11.2026: je eigenes Profil ein Satz „profil:<Name>“, damit Konflikte und Löschen nur dieses Profil betreffen."""

    def eigene(self, db):
        """Liefert die Wochenstunden je eigenem (nicht festem) Profil."""
        return {x["name"]: x["werte"]["wochenstunden"] for x in konfig.profile(db) if not x["fest"]}

    def regeln(self, wochenstunden):
        """Ändert die Wochenstunden rückwirkend."""
        konfig.aendern({"wochenstunden": wochenstunden}, "rueckwirkend")

    def test_zwei_geraete_legen_gleichzeitig_je_ein_profil_an(self):
        self.regeln(30)
        konfig.profil_speichern(self.a, "Teilzeit")
        self.regeln(20)
        konfig.profil_speichern(self.b, "Elternzeit")
        self.holen(self.b, self.a)
        self.holen(self.a, self.b)
        self.assertEqual(self.eigene(self.a), {"Teilzeit": 30.0, "Elternzeit": 20.0})
        self.assertEqual(self.eigene(self.b), self.eigene(self.a))
        self.assertEqual(self.a.konflikte(), {})

    def test_gleichzeitig_dasselbe_profil_geaendert_konflikt_nur_dafuer(self):
        self.regeln(30)
        konfig.profil_speichern(self.a, "Teilzeit")
        konfig.profil_speichern(self.a, "Andere")
        self.holen(self.b, self.a)
        self.weiter()
        self.regeln(25)
        konfig.profil_speichern(self.a, "Teilzeit", "#aa3300")
        self.weiter()
        self.regeln(35)
        konfig.profil_speichern(self.b, "Teilzeit")
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 1)
        self.assertEqual(list(self.a.konflikte()), [("meta", "profil:Teilzeit")])
        k = sync.konfliktliste(self.a)[0]
        self.assertEqual(k["titel"], "Profil Teilzeit")
        self.assertIn("25", k["hier"]["text"])
        self.assertIn("35", k["dort"]["text"])
        for text in (k["hier"]["text"], k["dort"]["text"]):
            self.assertNotIn("{", text)                                       # lesbar, kein Roh-JSON
        sync.entscheiden(self.a, "meta", "profil:Teilzeit", sync.DORT)
        self.assertEqual(self.eigene(self.a), {"Teilzeit": 35.0, "Andere": 30.0})

    def test_profil_text_in_der_konfliktliste(self):
        v = json.dumps({"werte": {**konfig.STANDARD, "wochenstunden": 38.5, "ho_modus": "kein"}, "akzent": "", "farbe": ""})
        self.assertEqual(sync.inhalt_text("meta", "profil:X", {"v": v}), "38,5 Std./Woche, Mo,Di,Mi,Do,Fr, Bayern, kein Homeoffice")
        v = json.dumps({"werte": {**konfig.STANDARD, "ho_grenze": 60}})
        self.assertEqual(sync.inhalt_text("meta", "profil:X", {"v": v}), "40 Std./Woche, Mo,Di,Mi,Do,Fr, Bayern, Homeoffice bis 60 %")
        self.assertEqual(sync.inhalt_text("meta", "profil:X", {"v": "kaputt"}), "Profil (nicht lesbar)")
        self.assertEqual(sync.inhalt_text("meta", "profil:X", None), "kein Eintrag (gelöscht)")

    def test_loeschen_wandert_mit_und_kommt_nicht_zurueck(self):
        konfig.profil_speichern(self.a, "Teilzeit")
        konfig.profil_speichern(self.a, "Bleibt")
        self.holen(self.b, self.a)
        self.holen(self.c, self.a)
        self.weiter()
        konfig.profil_loeschen(self.b, "Teilzeit")
        self.holen(self.a, self.b)
        self.holen(self.a, self.c)                                             # c kennt die Löschung noch nicht, bringt das Profil aber nicht zurück
        self.holen(self.c, self.a)
        for db in (self.a, self.b, self.c):
            self.assertEqual(list(self.eigene(db)), ["Bleibt"])
            self.assertEqual(db.konflikte(), {})

    def test_fester_name_auf_dem_empfaenger_geht_nicht_verloren(self):
        """Punkt 3: Heißt ein eigenes Profil wie ein festes Profil des Empfängers (aus dessen Datenordner), bleibt es dort gespeichert und wird
        beim nächsten Speichern nicht weggeschrieben; die Löschung wandert so nie auf andere Geräte."""
        konfig.profil_speichern(self.a, "Firma")
        konfig.profil_speichern(self.a, "Teilzeit")
        vorher = dict(konfig.PROFILE_FEST)
        try:
            konfig.PROFILE_FEST["Firma"] = {**konfig.PROFILE_FEST[BUERO_HOMEOFFICE], "voreinstellung": False}
            self.holen(self.b, self.a)
            konfig.profil_speichern(self.b, "Neu")
            konfig.profil_loeschen(self.b, "Teilzeit")
            self.assertIsNotNone(self.b.saetze()[("meta", "profil:Firma")]["wert"])
        finally:
            konfig.PROFILE_FEST.clear()
            konfig.PROFILE_FEST.update(vorher)
        self.holen(self.a, self.b)
        self.assertEqual(sorted(self.eigene(self.a)), ["Firma", "Neu"])

    def test_alte_datenbanken_mit_verschiedenen_profilen_werden_vereint(self):
        """Datenbanken mit dem Sammelsatz „profile“ (Fassung vom 18.11.2026) stellen beim Start auf je ein Profil um, ohne Verlust.
        Gleiche Profile auf beiden Seiten sind kein Konflikt, verschiedene werden vereint."""
        gemeinsam = {"werte": {**konfig.STANDARD, "wochenstunden": 30.0}, "akzent": "#112233", "farbe": "hell"}
        for db, eigen in ((self.a, {"Nur A": {"werte": {"wochenstunden": 20}, "akzent": "", "farbe": ""}}),
                          (self.b, {"Nur B": {"werte": {"wochenstunden": 25}, "akzent": "", "farbe": ""}})):
            db.tag_setzen(MO, 480, 0, "", "")
            con = sqlite3.connect(db.pfad)
            con.execute("INSERT INTO meta (k, v) VALUES ('profile', ?)", (json.dumps({"Gemeinsam": gemeinsam, **eigen, "a<b": {}}),))
            con.execute("INSERT INTO stand VALUES ('meta', 'profile', '2033-05-01T08:00:00+00:00', ?, ?, 0)", (db.geraet, json.dumps({db.geraet: 1})))
            con.commit()
            con.close()
        a, b = self.neu("a"), self.neu("b")                                     # Neustart: Umstellung
        self.assertTrue(any(n.startswith("vor-umstellung-") for n in os.listdir(os.path.join(self.t.name, "a", "sicherung"))))
        self.assertNotIn(("meta", "profile"), a.saetze())
        self.assertEqual(a.meta_lesen("profile"), None)
        self.holen(b, a)
        self.holen(a, b)
        for db in (a, b):
            self.assertEqual(self.eigene(db), {"Gemeinsam": 30.0, "Nur A": 20.0, "Nur B": 25.0})
            self.assertEqual(db.konflikte(), {})
        self.assertEqual(self.neu("a").saetze(), a.saetze())                    # die Umstellung läuft nur einmal

    def test_kaputter_sammelsatz_bleibt_stehen(self):
        from daten import db as dbmod
        con = sqlite3.connect(self.a.pfad)
        con.execute("INSERT INTO meta (k, v) VALUES ('profile', 'kein json')")
        con.commit()
        con.close()
        a = self.neu("a")
        self.assertEqual((a.meta_lesen("profile"), a.meta_lesen(dbmod.PROFILE_UNLESBAR)), (None, "kein json"))
        self.assertNotIn(("meta", "profile"), a.saetze())
        sync.paket_lesen(sync.paket(a))                                 # die eigene Datei bleibt gültig

    def test_alte_sicherung_mit_sammelsatz_bleibt_lesbar(self):
        from daten import db as dbmod
        con = sqlite3.connect(self.a.pfad)
        con.execute("INSERT INTO meta (k, v) VALUES ('profile', ?)", (json.dumps({"Alt": {"werte": {}, "akzent": "", "farbe": ""}}),))
        con.execute("INSERT INTO stand VALUES ('meta', 'profile', '2033-05-01T08:00:00+00:00', ?, ?, 0)", (self.a.geraet, json.dumps({self.a.geraet: 1})))
        con.commit()
        con.close()
        dbmod.pruefe_sicherung(self.a.pfad)
        self.b.wiederherstellen(self.a.pfad, os.path.join(self.t.name, "sich"))
        self.assertEqual(list(self.eigene(self.b)), ["Alt"])
        self.assertNotIn(("meta", "profile"), self.b.saetze())


class WiederherstellenGiltUeberall(Geraete):
    """Sync-Fund 5 (08.12.2026): Der wiederhergestellte Stand wird der neueste und geht an die anderen Geräte. Vorher trugen die eingespielten
    Einträge ihre alten Fassungen, und das nächste Synchronisieren holte den Fehler zurück, den das Wiederherstellen zurücknehmen sollte."""

    def setUp(self):
        """A und B sind gleich (MO und MI eingetragen), A hat davon eine Sicherung."""
        super().setUp()
        self.ordner = os.path.join(self.t.name, "sich")
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.a.tag_setzen(MI, 300, 0, "", "")
        self.holen(self.b, self.a)
        self.sicherung = os.path.join(self.t.name, "sicherung.db")
        with open(self.sicherung, "wb") as f:
            f.write(self.a.sicherung_bytes())
        self.weiter()

    def fehler_auf_b(self):
        """B ändert MO, legt DI an und löscht MI; A übernimmt das."""
        self.b.tag_setzen(MO, 0, 450, "", "")
        self.b.tag_setzen(DI, 400, 0, "", "")
        self.b.tag_setzen(MI, 0, 0, "", "")
        self.holen(self.a, self.b)
        self.weiter()

    def test_wiederhergestellter_stand_geht_an_die_anderen(self):
        self.fehler_auf_b()
        self.a.wiederherstellen(self.sicherung, self.ordner, neuester_stand=True)
        self.assertEqual(self.holen(self.a, self.b)["uebernommen"], 0)                 # A holt den Fehler nicht zurück
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self.assertEqual((self.tag(self.b, MO).ho, self.tag(self.b, DI), self.tag(self.b, MI).ho), (480, None, 300))
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.b))
        self.assertEqual((self.a.konflikte(), self.b.konflikte()), ({}, {}))

    def test_aenderung_die_a_nie_sah_wird_konflikt(self):
        """Grenze der Entscheidung: Was B nach der Sicherung änderte und A nie gesehen hat, wird ein Konflikt, keine stille Übernahme."""
        self.b.tag_setzen(MO, 0, 450, "", "")
        self.a.wiederherstellen(self.sicherung, self.ordner, neuester_stand=True)
        r = self.holen(self.a, self.b)
        self.assertEqual((r["uebernommen"], r["konflikte"]), (0, 1))
        self.assertEqual(self.tag(self.a, MO).ho, 480)

    def test_offener_konflikt_kommt_nicht_zurueck(self):
        """Fund F21 (12.12.2026): A hat einen offenen Konflikt mit B. Das Wiederherstellen kennt danach auch die Fassung von B aus dem Konflikt,
        sonst kommt der Konflikt beim nächsten Sync zurück und B behält seinen Wert."""
        self.a.tag_setzen(MO, 100, 0, "", "")
        self.b.tag_setzen(MO, 200, 0, "", "")
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 1)
        self.a.wiederherstellen(self.sicherung, self.ordner, neuester_stand=True)
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 0)
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self.assertEqual(self.tag(self.b, MO).ho, 480)
        self.assertEqual((self.a.konflikte(), self.b.konflikte()), ({}, {}))

    def test_neue_eingabe_danach_gewinnt(self):
        self.fehler_auf_b()
        self.a.wiederherstellen(self.sicherung, self.ordner, neuester_stand=True)
        self.holen(self.b, self.a)
        self.weiter()
        self.a.tag_setzen(MO, 360, 0, "", "")
        self.assertEqual(self.holen(self.b, self.a)["uebernommen"], 1)
        self.assertEqual(self.tag(self.b, MO).ho, 360)

    def test_abschnitte_und_einstellungen_nach_der_sicherung_verschwinden_ueberall(self):
        """Elternteilzeit-Abschnitt und Einstellung (meta) gab es erst nach der Sicherung: Nach dem Wiederherstellen sind sie auch auf B weg,
        die eigene Sync-Datei bleibt gültig und eine neue Sicherung besteht die Prüfung."""
        self.b.abschnitt_speichern(Abschnitt(date(2033, 1, 1), date(2033, 6, 30), 20.0, "elternteilzeit", "Mo,Di,Mi"))
        self.b.meta_setzen("gleitzeit_start_min", 90)
        self.holen(self.a, self.b)
        self.weiter()
        self.a.wiederherstellen(self.sicherung, self.ordner, neuester_stand=True)
        self.holen(self.b, self.a)
        self.assertEqual((self.b.abschnitte(), self.b.meta_lesen("gleitzeit_start_min")), ([], None))
        self.assertEqual(self.inhalt(self.a), self.inhalt(self.b))
        sync.paket_lesen(sync.paket(self.a))
        neu = os.path.join(self.t.name, "danach.db")
        with open(neu, "wb") as f:
            f.write(self.a.sicherung_bytes())
        pruefe_sicherung(neu)

    def test_ohne_schalter_keine_loeschmarken(self):
        """Werkseinstellungen spielen eine leere Datenbank ein: Dort darf nichts als gelöscht an andere Geräte gehen."""
        leer = os.path.join(self.t.name, "leer.db")
        Db(leer)
        self.a.wiederherstellen(leer, self.ordner)
        self.assertEqual(self.a.saetze(), {})


class UnbekannteProfilnamen(Geraete):
    """Auftrag 18.11.2026: Die mitgelieferten Profile heißen „Büro + Homeoffice“ und „Nur Büro“; frühere Namen kennt die App nicht mehr.
    Ein Ein/Aus für ein Profil, das es weder fest noch eigen gibt, verwirft sie beim Laden; die Regeln bleiben, eigene Profile behalten ihren Namen."""

    EIGEN = json.dumps({"werte": {**konfig.STANDARD, "wochenstunden": 30.0}, "akzent": "", "farbe": ""}, sort_keys=True)
    satz, datei, profil_satz, eigene = Eingang.satz, Eingang.datei, Eingang.profil_satz, ProfileImSync.eigene

    def alt_schreiben(self, db, schalter=None, **profile):
        """Schreibt den Stand einer alten Fassung direkt in die Datei: Ein/Aus je Profil und eigene Profile samt Protokoll."""
        db.tag_setzen(MO, 480, 0, "", "")
        con = sqlite3.connect(db.pfad)
        if schalter is not None:
            con.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (konfig.SCHALTER, json.dumps(schalter)))
        for name, text in profile.items():
            con.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (konfig.PROFIL_VORSILBE + name, text))
            con.execute("INSERT OR REPLACE INTO stand VALUES ('meta', ?, '2033-05-01T08:00:00+00:00', ?, ?, 0)",
                        (konfig.PROFIL_VORSILBE + name, db.geraet, json.dumps({db.geraet: 1})))
        con.commit()
        con.close()

    def schalter(self, db):
        """Liefert die gespeicherten Schalter der Datenbank."""
        return json.loads(db.meta_lesen(konfig.SCHALTER) or "{}")

    def test_verwaister_schalter_wird_beim_laden_verworfen(self):
        self.alt_schreiben(self.a, {"Altes Profil": False, NUR_BUERO: False, "Teilzeit": True}, Teilzeit=self.EIGEN)
        konfig.aendern({"wochenstunden": 38.5}, "rueckwirkend")
        konfig.speichern(self.a)
        a = self.neu("a")
        konfig.laden(a)
        self.assertEqual(self.schalter(a), {NUR_BUERO: False, "Teilzeit": True})
        self.assertEqual(konfig.CFG["wochenstunden"], 38.5)                    # die Regeln bleiben
        self.assertNotIn(("meta", konfig.SCHALTER), a.saetze())                 # Ein/Aus bleibt je Gerät
        konfig.laden(a)
        self.assertEqual(self.schalter(a), {NUR_BUERO: False, "Teilzeit": True})

    def test_eigenes_profil_behaelt_seinen_namen(self):
        self.alt_schreiben(self.b, None, **{"Altes Profil": self.EIGEN})
        b = self.neu("b")
        konfig.laden(b)
        self.holen(self.a, b)
        self.assertEqual(self.eigene(self.a), {"Altes Profil": 30.0})

    def test_namen_mit_plus_leerzeichen_und_umlaut_gehen_ueberall_durch(self):
        from daten import db as dbmod
        for name in (BUERO_HOMEOFFICE, NUR_BUERO, BUERO_HOMEOFFICE + " (2)"):
            self.assertTrue(konfig.profil_name_gueltig(name), name)
            self.assertTrue(dbmod.SYNC_META.fullmatch(konfig.PROFIL_VORSILBE + name), name)
        konfig.profil_schalten(self.a, NUR_BUERO, False)
        konfig.laden(self.a)
        self.assertFalse({x["name"]: x["aktiv"] for x in konfig.profile(self.a)}[NUR_BUERO])
        konfig.profil_speichern(self.b, BUERO_HOMEOFFICE + " (2)")
        self.holen(self.a, self.b)
        self.assertEqual(list(self.eigene(self.a)), [BUERO_HOMEOFFICE + " (2)"])

    def test_sicherung_mit_verwaistem_schalter(self):
        from daten import db as dbmod
        self.alt_schreiben(self.a, {"Altes Profil": False, BUERO_HOMEOFFICE: False})
        dbmod.pruefe_sicherung(self.a.pfad)
        self.b.wiederherstellen(self.a.pfad, os.path.join(self.t.name, "sich"))
        konfig.laden(self.b)
        self.assertEqual(self.schalter(self.b), {BUERO_HOMEOFFICE: False})


class GrundregelnNurFuerNeueDatenbank(Geraete):
    """Review 18.11.2026 (Punkt 4): Die Regeln des Voreinstellungs-Profils aus dem Datenordner gelten nur für eine wirklich neue Datenbank
    und werden dann gespeichert. Eine bestehende Datenbank ohne gespeicherte Regeln rechnet weiter mit den eingebauten Regeln."""

    def setUp(self):
        """Fügt ein festes Profil „Firma“ mit 40,5 Wochenstunden als Voreinstellung hinzu."""
        super().setUp()
        self.vorher = dict(konfig.PROFILE_FEST)
        konfig.PROFILE_FEST["Firma"] = {**konfig.PROFILE_FEST[BUERO_HOMEOFFICE], "werte": {**konfig.STANDARD, "wochenstunden": 40.5}, "voreinstellung": True}

    def tearDown(self):
        """Stellt die festen Profile wieder her."""
        konfig.PROFILE_FEST.clear()
        konfig.PROFILE_FEST.update(self.vorher)
        super().tearDown()

    def test_bestehende_datenbank_ohne_regeln_bleibt_bei_standard(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.b.abschnitt_speichern(Abschnitt(date(2033, 1, 1), date(2033, 6, 30), 20.0, "elternteilzeit", "Mo,Di,Mi"))
        self.c.tag_setzen(MO, 480, 0, "", "")
        self.c.tag_setzen(MO, 0, 0, "", "")                                   # nur noch eine Löschmarke: auch nicht neu
        for db in (self.a, self.b, self.c):
            konfig.laden(db)
            self.assertEqual(konfig.fuer(date(2020, 1, 1))["wochenstunden"], 40.0)
            self.assertIsNone(db.meta_lesen("konfig"))

    def test_neue_datenbank_schreibt_die_voreinstellung_fest(self):
        konfig.laden(self.a)
        self.assertEqual(konfig.CFG["wochenstunden"], 40.5)
        self.assertIn(("meta", "konfig"), self.a.saetze())                     # festgeschrieben: wandert mit
        konfig.zuruecksetzen()
        self.a.tag_setzen(MO, 480, 0, "", "")
        konfig.laden(self.a)
        self.assertEqual(konfig.CFG["wochenstunden"], 40.5)

    def test_neue_datenbank_mit_eingebauten_regeln_schreibt_nichts(self):
        """Ohne Voreinstellung aus dem Datenordner („Standard“ = eingebaute Regeln) bleibt alles wie bisher: kein Satz, also kein Konflikt beim Beitritt."""
        del konfig.PROFILE_FEST["Firma"]
        konfig.laden(self.a)
        self.assertIsNone(self.a.meta_lesen("konfig"))
        konfig.aendern({"wochenstunden": 30}, "rueckwirkend")
        konfig.speichern(self.b)
        self.holen(self.a, self.b)
        self.assertEqual(self.a.konflikte(), {})
        self.assertEqual(konfig.CFG["wochenstunden"], 30.0)

    def test_neues_geraet_waehlt_die_voreinstellung_ohne_konflikt(self):
        """Neues Handy beantwortet „Wie arbeitest du?“ mit dem Profil, dessen Regeln die eingebauten sind: kein Regel-Satz, also kein Konflikt beim Beitritt."""
        del konfig.PROFILE_FEST["Firma"]
        konfig.aendern({"wochenstunden": 30}, "rueckwirkend")
        konfig.speichern(self.a)
        konfig.laden(self.b)                                                  # b läuft in einem eigenen Prozess: seine Regeln, nicht die von a
        konfig.profil_waehlen(self.b, BUERO_HOMEOFFICE)
        self.assertIsNone(self.b.meta_lesen("konfig"))
        self.holen(self.b, self.a)
        self.assertEqual(self.b.konflikte(), {})


class Ablauf(unittest.TestCase):
    """Zwei Geräte mit eigenem Datenordner und einem gemeinsamen Ziel (wie ein Cloud-Ordner)."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und legt zwei Geräte mit gleichem Passwort und eigenem Salz an einem Ziel im Speicher an."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ziel = TestZiel("drive")
        self.oa, self.ob = os.path.join(self.t.name, "a"), os.path.join(self.t.name, "b")
        self.a, self.b = (Db(os.path.join(o, "zeiterfassung.db"), sicherung.geraet_lesen(self.mk(o))["geraet"]) for o in (self.oa, self.ob))
        sicherung.passwort_setzen(self.oa, PASSWORT)
        sicherung.passwort_setzen(self.ob, PASSWORT)                              # gleiches Passwort, aber jedes Gerät hat sein eigenes Salz

    def test_beschaedigte_zaehlung_wird_beim_zusammenfuehren_verworfen(self):
        """In geraet.json bleiben nach einer Synchronisierung nur Zählungseinträge, die Objekte sind; Unbrauchbares wird nicht weitergeschleppt."""
        sicherung.geraet_aendern(self.oa, **{"abgleich_zaehlung": {"ordner:": 5, "server:": ["x"], "github:": {"aktiv": ["b"], "weg": []}}})
        sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual(set(sicherung.geraet_lesen(self.oa)["abgleich_zaehlung"]), {"github:", ""})

    def test_drei_geraete_eines_meldet_sich_ab_die_anderen_gleichen_weiter_ab(self):
        """Wunsch vom 17.11.2026: Das Abschalten gilt je Gerät. Die anderen zählen mit und synchronisieren weiter, solange es mindestens zwei sind.
        Ist ein Gerät allein übrig, schaltet es die Synchronisierung von selbst ab."""
        oc = os.path.join(self.t.name, "c")
        c = Db(os.path.join(oc, "zeiterfassung.db"), sicherung.geraet_lesen(self.mk(oc))["geraet"])
        sicherung.passwort_setzen(oc, PASSWORT)
        alle = ((self.a, self.oa), (self.b, self.ob), (c, oc))
        for _ in range(2):                                                            # jeder hat die Dateien der anderen gelesen
            for db, o in alle:
                sync.synchronisieren(db, o, self.ziel, PASSWORT)
        st = lambda db, o: sync.stand(db, o, self.ziel)
        self.assertEqual([st(db, o)["geraete_aktiv"] for db, o in alle], [3, 3, 3])
        sync.modul_setzen(self.oa, True)                                          # A schaltet ab
        self.assertTrue(sync.letzter_offen(self.oa))
        sync.synchronisieren(self.a, self.oa, self.ziel)                               # der letzte Sync: A meldet sich ab
        sync.abmelden(self.oa)
        with self.assertRaises(sync.SyncFehler):
            sync.synchronisieren(self.a, self.oa, self.ziel)                           # danach keiner mehr
        self.b.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel)
        r = sync.synchronisieren(c, oc, self.ziel)                                     # B und C synchronisieren weiter
        self.assertTrue(r["ok"])
        self.assertEqual(r["uebernommen"], 1)
        self.assertEqual((st(c, oc)["geraete_aktiv"], st(c, oc)["geraete_weg"], st(c, oc)["modul_aus"]), (2, 1, False))
        self.assertEqual(st(self.b, self.ob)["modul_aus"], False)
        sync.modul_setzen(self.ob, True)                                          # B schaltet auch ab
        sync.synchronisieren(self.b, self.ob, self.ziel)
        sync.abmelden(self.ob)
        sync.synchronisieren(c, oc, self.ziel)                                         # C ist allein übrig: schaltet von selbst ab und meldet sich dabei ab
        s = st(c, oc)
        self.assertEqual((s["modul_aus"], s["allein"], s["letzter_offen"], s["geraete_aktiv"]), (True, True, True, 0))
        sync.abmelden(oc)
        self.assertTrue(sync.aus(oc))
        sync.modul_setzen(self.oa, False)                                         # A schaltet wieder ein: synchronisiert wieder, die Zählung beginnt neu
        self.assertTrue(sync.synchronisieren(self.a, self.oa, self.ziel)["ok"])
        self.assertFalse(sicherung.geraet_lesen(self.oa)["abgleich_aus"])            # A bleibt an und wartet auf Partner: Sonst ließe sich der Sync nie wieder beginnen

    def mk(self, ordner):
        """Legt den Ordner an und liefert ihn."""
        os.makedirs(ordner)
        return ordner

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her, setzt die Einstellungen zurück und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self.runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def test_eigene_datei_im_alten_format_wird_neu_geschrieben(self):
        """Nach dem Update auf AES liegt die eigene Datei noch im Format 1 im Ordner. Die nächste Synchronisierung ersetzt sie, auch ohne neue Änderung."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.a, self.oa, self.ziel)
        name = sicherung.sync_name(self.a.geraet)
        self.assertEqual(sicherung.kopf_lesen(self.ziel.dateien[name])["format"], sicherung.FORMAT)
        self.assertEqual(sicherung.geraet_lesen(self.oa)["abgleich_format"], sicherung.FORMAT)
        vorher = self.ziel.dateien[name]
        sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual(self.ziel.dateien[name], vorher)                       # nichts geändert: kein neuer Upload
        sicherung.geraet_aendern(self.oa, **{"abgleich_format": 1})                    # Stand eines Geräts vor dem Update
        sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertNotEqual(self.ziel.dateien[name], vorher)
        self.assertEqual(sicherung.geraet_lesen(self.oa)["abgleich_format"], sicherung.FORMAT)

    def test_passwort_gilt_auch_wenn_der_inhalt_scheitert(self):
        """Das Passwort öffnet die Datei, ihr Inhalt wird aber abgelehnt: Der Schlüssel bleibt trotzdem gemerkt (sonst müsste man es nach der Korrektur erneut eingeben)."""
        g = sicherung.geraet_lesen(self.oa)
        name = sicherung.sync_name(g["geraet"])
        self.ziel.ablegen(name, sicherung.packen(b"kein json", "abgleich", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"], g["geraet"], "2033-05-02T08:00:00"))
        r = sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.assertEqual((r["ok"], r["fehler"], r["gesperrt"]), (False, sync.UNGUELTIG, 0))
        r = sync.synchronisieren(self.b, self.ob, self.ziel)                     # ohne Passwort: nicht mehr gesperrt
        self.assertEqual((r["fehler"], r["gesperrt"]), (sync.UNGUELTIG, 0))

    def test_fremder_schluessel_wird_je_lauf_einmal_gemerkt(self):
        """Zwei Dateien mit demselben fremden Salz: Der Lauf merkt den Schlüssel bei der ersten und kennt ihn bei der zweiten schon (der Stand des
        Geräts wird im Lauf ersetzt, sync._neue_datei_pruefen), statt ihn erneut aus dem Passwort abzuleiten und zu speichern."""
        g = sicherung.geraet_lesen(self.oa)
        eigener, salz = bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"])
        for geraet in (g["geraet"], "0123456789abcdef"):                         # zweites Gerät mit demselben Schlüssel
            self.ziel.ablegen(sicherung.sync_name(geraet), sicherung.packen(sync.paket(self.a), "abgleich", eigener, salz, g["runden"], geraet, "2033-05-02T08:00:00"))
        with mock.patch.object(sicherung, "fremden_schluessel_merken", wraps=sicherung.fremden_schluessel_merken) as merken:
            r = sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.assertEqual((r["ok"], r["gesperrt"], r["geraete"]), (True, 0, 2))
        self.assertEqual(merken.call_count, 1)

    def test_falsches_passwort_wird_gemeldet(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.a, self.oa, self.ziel)
        r = sync.synchronisieren(self.b, self.ob, self.ziel, "Falsch-geraten-1")
        self.assertEqual((r["ok"], r["fehler"], r["gesperrt"]), (False, sync.PASSWORT_FALSCH, 1))
        self.assertEqual(sync.synchronisieren(self.b, self.ob, self.ziel)["fehler"], "")     # ohne Eingabe nur der Hinweis „Ein anderes Gerät wartet“

    def test_hin_und_her_ueber_das_ziel(self):
        self.a.tag_setzen(MO, 480, 0, "", "streng geheim")
        r = sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual((r["ok"], r["geraete"], r["gesperrt"]), (True, 0, 0))
        name = sicherung.sync_name(self.a.geraet)
        self.assertEqual(list(self.ziel.dateien), [name])
        self.assertNotIn(b"geheim", self.ziel.dateien[name])                    # verschlüsselt
        self.assertNotIn(b"2033-05-02", self.ziel.dateien[name])
        r = sync.synchronisieren(self.b, self.ob, self.ziel)                     # B kennt den Schlüssel von A noch nicht
        self.assertEqual((r["ok"], r["geraete"], r["gesperrt"]), (True, 0, 1))
        self.assertEqual(self.b.tage_alle(), [])
        self.assertEqual(sync.synchronisieren(self.b, self.ob, self.ziel, "Falsch-geraten-1")["gesperrt"], 1)
        r = sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)           # einmal das Passwort, danach nie wieder
        self.assertEqual((r["geraete"], r["uebernommen"], r["gesperrt"]), (1, 1, 0))
        self.assertEqual(self.b.tage_alle()[0].notiz, "streng geheim")
        self.b.tag_setzen(DI, 0, 480, "", "")
        self.assertEqual(sync.synchronisieren(self.b, self.ob, self.ziel)["gesperrt"], 0)
        r = sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        self.assertEqual((r["geraete"], r["uebernommen"]), (1, 1))
        self.assertEqual(len(self.a.tage_alle()), 2)
        self.assertEqual(len(self.ziel.dateien), 2)                             # je Gerät eine Datei, kein Anwachsen
        text = open(os.path.join(self.oa, sicherung.GERAET_DATEI), encoding="utf-8").read()
        self.assertNotIn(PASSWORT, text)
        s = sync.stand(self.a, self.oa, self.ziel)
        self.assertEqual((s["passwort"], s["letzter"]["ok"], s["konflikte"]), (True, True, []))
        self.assertNotIn("schluessel", json.dumps(s))

    def test_nur_geaendertes_wird_gelesen_und_geschrieben(self):
        """Ohne Änderung bleibt die eigene Datei, wie sie ist (jede neue Datei kostet einen Upload), und unveränderte fremde Dateien werden nicht neu entschlüsselt."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        name_a, name_b = sicherung.sync_name(self.a.geraet), sicherung.sync_name(self.b.geraet)
        vorher = dict(self.ziel.dateien)
        entschluesselt, echt = [], sicherung.auspacken
        sicherung.auspacken = lambda roh, **kw: (entschluesselt.append(1), echt(roh, **kw))[1]
        try:
            r = sync.synchronisieren(self.b, self.ob, self.ziel)
        finally:
            sicherung.auspacken = echt
        self.assertEqual((r["ok"], r["geraete"], r["uebernommen"], entschluesselt), (True, 1, 0, []))
        self.assertEqual(self.ziel.dateien, vorher)
        self.b.tag_setzen(DI, 480, 0, "", "")                                 # nach einer Änderung wird geschrieben
        sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertNotEqual(self.ziel.dateien[name_b], vorher[name_b])
        self.assertEqual(self.ziel.dateien[name_a], vorher[name_a])
        del self.ziel.dateien[name_b]                                       # fehlt die eigene Datei im Ordner, wird sie wieder angelegt
        sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertIn(name_b, self.ziel.dateien)
        sicherung.passwort_setzen(self.ob, "Neues-Passwort-77")               # neues Passwort: die eigene Datei wird neu verschlüsselt
        alt = self.ziel.dateien[name_b]
        sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertNotEqual(sicherung.kopf_lesen(self.ziel.dateien[name_b])["salz"], sicherung.kopf_lesen(alt)["salz"])
        self.assertEqual(sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)["gesperrt"], 1)      # A kennt das neue Passwort nicht
        self.assertEqual(sync.synchronisieren(self.a, self.oa, self.ziel, "Neues-Passwort-77")["uebernommen"], 1)

    def test_konflikt_ueber_das_ziel(self):
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.b.tag_setzen(MO, 0, 480, "", "")
        sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertEqual(len(sync.stand(self.b, self.ob, self.ziel)["konflikte"]), 1)
        sync.entscheiden(self.b, "tag", "2033-05-02", sync.HIER)
        sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertEqual(sync.synchronisieren(self.a, self.oa, self.ziel)["uebernommen"], 1)
        self.assertEqual((self.a.tage_alle()[0].dst, self.a.konflikte()), (480, {}))

    def test_fehler(self):
        with tempfile.TemporaryDirectory() as neu:
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sync.synchronisieren(Db(os.path.join(neu, "zeiterfassung.db")), neu, self.ziel)
            self.assertEqual(str(f.exception), sicherung.KEIN_PASSWORT)
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sync.synchronisieren(self.a, self.oa, None)
        self.assertEqual(str(f.exception), sicherung.KEIN_ZIEL)
        for stoerung, text in (("weg", sicherung.ZIEL_WEG), ("voll", sicherung.ZIEL_VOLL)):
            self.ziel.stoerung = stoerung
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sync.synchronisieren(self.a, self.oa, self.ziel)
            self.assertEqual(str(f.exception), text)
            self.assertEqual(sync.stand(self.a, self.oa, None)["letzter"]["fehler"], text)
        self.ziel.stoerung = None
        self.a.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.a, self.oa, self.ziel)
        name = sicherung.sync_name(self.a.geraet)
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.b.tag_setzen(MO, 0, 0, "", "")
        kaputt = bytearray(self.ziel.dateien[name])                             # beschädigte Datei eines anderen Geräts
        kaputt[100] ^= 1
        self.ziel.dateien[name] = bytes(kaputt)
        self.b.tag_setzen(DI, 480, 0, "", "")
        r = sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertEqual((r["ok"], r["fehler"], r["geraete"]), (False, sync.UNGUELTIG, 0))
        self.assertEqual(len(self.b.tage_alle()), 1)                            # nichts übernommen, eigene Daten unberührt
        self.assertIn(sicherung.sync_name(self.b.geraet), self.ziel.dateien)                 # der eigene Stand ist trotzdem abgelegt
        g = sicherung.geraet_lesen(self.ob)                                     # eine Sicherungsdatei unter dem Namen einer Sync-Datei: abgelehnt
        self.ziel.dateien[name] = sicherung.packen(self.b.sicherung_bytes(), "sqlite", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"])
        self.assertEqual(sync.synchronisieren(self.b, self.ob, self.ziel)["fehler"], sync.UNGUELTIG)

    def test_automatik(self):
        t0 = datetime(2033, 5, 2, 9, 0, 0)
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):              # ab Werk an nur am Server (sync.automatisch)
            zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, t0, (-1, None))
        self.assertIsNone(r)                                                    # aus
        sicherung.geraet_aendern(self.oa, **{"abgleich_auto": True})
        zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, t0, zustand)
        self.assertTrue(r["ok"])
        self.assertIsNone(sync.automatik_schritt(self.a, self.oa, self.ziel, t0 + timedelta(minutes=1), zustand)[1])       # nichts geändert, keine 10 Minuten
        self.a.tag_setzen(MO, 480, 0, "", "")
        zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, t0 + timedelta(minutes=1, seconds=30), zustand)
        self.assertTrue(r["ok"])                                                # nach einer Änderung sofort
        self.assertIsNone(sync.automatik_schritt(self.a, self.oa, self.ziel, t0 + timedelta(minutes=11), zustand)[1])
        zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, t0 + timedelta(minutes=11, seconds=40), zustand)
        self.assertTrue(r["ok"])                                                # sonst alle 10 Minuten (Entscheidung des Entwicklers 20.12.2026, vorher 15)
        zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, t0 + timedelta(minutes=22), zustand)
        self.assertTrue(r["ok"])
        self.ziel.stoerung = "weg"
        zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, t0 + timedelta(minutes=48), zustand)
        self.assertEqual(r, {"ok": False, "fehler": sicherung.ZIEL_WEG})


class Schnittstelle(unittest.TestCase):
    """Prüft die HTTP-Schnittstelle der Synchronisierung: nur in lokalen Fassungen, Ablauf mit Konflikt, Ordner, Demo, fremde Seite und Hilfe."""
    @classmethod
    def setUpClass(cls):
        """Senkt die Schlüssel-Runden und startet einen Server mit einem lokalen Ziel im Speicher."""
        cls.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.ziel = TestZiel("lokal")
        cls.httpd.RequestHandlerClass.handy_ziel = cls.ziel
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stellt die Schlüssel-Runden wieder her, hält den Server an und setzt die Einstellungen zurück."""
        sicherung.RUNDEN = cls.runden
        cls.httpd.shutdown()
        cls.httpd.server_close()
        konfig.zuruecksetzen()

    def setUp(self):
        """Stellt die Fassung „desktop“ ein."""
        os.environ["HO_PLATTFORM"] = "desktop"

    def tearDown(self):
        """Entfernt die Fassung aus der Umgebung."""
        os.environ.pop("HO_PLATTFORM", None)

    def js(self, methode, pfad, daten=None, kopf=None):
        """Schickt Daten als JSON, wahlweise mit Zusatz-Kopfzeilen, und liefert Status und die gelesene JSON-Antwort."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, kopf=kopf, timeout=20)

    def test_1_nur_in_lokalen_fassungen(self):
        os.environ["HO_PLATTFORM"] = "server"
        self.assertEqual(self.js("GET", "/api/abgleich")[1]["plattform"], "server")     # seit 20261116.2400 synchronisiert auch der Server (tests/test_ablage.py)
        os.environ["HO_PLATTFORM"] = "desktop"
        self.assertEqual(self.js("GET", "/api/handysicherung")[0], 404)         # die Sicherungs-Karte gibt es nur am Handy
        self.assertEqual(self.js("GET", "/api/sicherung/info")[1]["plattform"], "desktop")
        self.assertRegex(self.db.geraet, r"^[0-9a-f]{16}$")

    def test_2_ablauf_mit_konflikt(self):
        s, d = self.js("GET", "/api/abgleich")
        self.assertEqual((s, d["passwort"], d["auto"], d["letzter"], d["konflikte"]), (200, False, False, None, []))
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {})[1]["fehler"], sicherung.KEIN_PASSWORT)
        self.assertEqual(self.js("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})[1]["passwort"], True)
        self.assertEqual(self.js("PUT", "/api/abgleich", {"auto": True})[1]["auto"], True)
        self.assertEqual(self.js("PUT", "/api/abgleich", {"auto": "ja"})[0], 400)
        self.js("PUT", "/api/tag", {"datum": "2033-05-02", "ho": "08:00"})
        # ein zweites Gerät (eigener Ordner, gleiches Ziel) ändert denselben Tag
        with tempfile.TemporaryDirectory() as zweit:
            sicherung.passwort_setzen(zweit, PASSWORT)
            db2 = Db(os.path.join(zweit, "zeiterfassung.db"), sicherung.geraet_lesen(zweit)["geraet"])
            db2.tag_setzen(MO, 0, 480, "", "im Büro")
            db2.tag_setzen(DI, 480, 0, "", "")
            sync.synchronisieren(db2, zweit, self.ziel)
        s, d = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((s, d["letzter"]["gesperrt"]), (200, 1))
        s, d = self.js("POST", "/api/abgleich/jetzt", {"passwort": PASSWORT})
        self.assertEqual((s, d["letzter"]["geraete"], d["letzter"]["uebernommen"], len(d["konflikte"])), (200, 1, 1, 1))
        k = d["konflikte"][0]
        self.assertEqual((k["titel"], k["hier"]["text"], k["dort"]["text"]), ("Mo 02.05.2033", "Homeoffice 08:00", "Büro 08:00, Notiz „im Büro“"))
        antwort = json.dumps(d)
        g = sicherung.geraet_lesen(self.ordner)
        for geheim in (PASSWORT, self.ordner, g["schluessel"], g["salz"], "fremde"):
            self.assertNotIn(geheim, antwort)
        tage = {t["datum"]: t for t in self.js("GET", "/api/monat/2033/5")[1]["tage"]}
        self.assertEqual((tage["2033-05-02"]["ho"], tage["2033-05-03"]["ho"]), ("08:00", "08:00"))          # eigener Eintrag bleibt, der neue Tag ist da
        self.assertEqual(self.js("POST", "/api/abgleich/entscheiden", {"art": "tag", "schluessel": "2033-05-02", "wahl": "beide"})[0], 400)
        self.assertEqual(self.js("POST", "/api/abgleich/entscheiden", {"art": "tag", "schluessel": "2033-05-09", "wahl": "hier"})[0], 400)
        s, d = self.js("POST", "/api/abgleich/entscheiden", {"art": "tag", "schluessel": "2033-05-02", "wahl": "dort"})
        self.assertEqual((s, d["konflikte"]), (200, []))
        tage = {t["datum"]: t for t in self.js("GET", "/api/monat/2033/5")[1]["tage"]}
        self.assertEqual((tage["2033-05-02"]["ho"], tage["2033-05-02"]["dst"]), ("", "08:00"))
        self.assertEqual(self.js("POST", "/api/abgleich/entscheiden", {"alle": "hier"})[0], 200)

    def test_3_ordner_nur_am_desktop(self):
        s, d = self.js("PUT", "/api/abgleich", {"ordner": self.ordner})
        self.assertEqual(s, 200)
        self.assertEqual((sicherung.geraet_lesen(self.ordner)["ziel_ordner"], d["ordner"]), (self.ordner, self.ordner))
        for falsch in (os.path.join(self.ordner, "gibt-es-nicht"), "relativ/pfad", 5, "x" * 600):
            self.assertEqual(self.js("PUT", "/api/abgleich", {"ordner": falsch})[0], 400, falsch)
        self.assertEqual(self.js("PUT", "/api/abgleich", {"ordner": ""})[0], 200)
        os.environ["HO_PLATTFORM"] = "android"
        self.assertEqual(self.js("PUT", "/api/abgleich", {"ordner": self.ordner})[0], 400)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["ziel_ordner"], "")

    def test_3_ordner_schaltet_automatik_ein(self):
        """Abnahme 16.12.2026: Ein neu eingetragener Ordner schaltet „Automatisch synchronisieren“ ein wie Server und GitHub."""
        sicherung.geraet_aendern(self.ordner, ziel_ordner="", abgleich_auto=False, sync_auto_gewaehlt=False)   # die Klasse teilt den Dienst
        self.assertEqual(self.js("PUT", "/api/abgleich", {"ordner": self.ordner})[0], 200)
        self.assertTrue(sicherung.geraet_lesen(self.ordner)["abgleich_auto"])

    def test_3_ordner_laesst_bewusst_ausgeschaltete_automatik_aus(self):
        """Hat die Person die Automatik selbst ausgeschaltet, bleibt sie beim Eintragen eines Ordners aus; eine Wahl derselben Anfrage gilt."""
        sicherung.geraet_aendern(self.ordner, ziel_ordner="", abgleich_auto=False, sync_auto_gewaehlt=False)   # die Klasse teilt den Dienst
        self.assertEqual(self.js("PUT", "/api/abgleich", {"auto": False})[0], 200)
        self.assertEqual(self.js("PUT", "/api/abgleich", {"ordner": self.ordner})[0], 200)
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_auto"])
        self.assertEqual(self.js("PUT", "/api/abgleich", {"ordner": "", "auto": False})[0], 200)
        sicherung.geraet_aendern(self.ordner, sync_auto_gewaehlt=False)
        self.assertEqual(self.js("PUT", "/api/abgleich", {"ordner": self.ordner, "auto": False})[0], 200)
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_auto"])

    def test_4_demo_und_fremde_seite(self):
        for m, p in (("PUT", "/api/abgleich"), ("POST", "/api/abgleich/passwort"), ("POST", "/api/abgleich/jetzt"), ("POST", "/api/abgleich/entscheiden")):
            self.assertEqual(self.js(m, p, {"passwort": PASSWORT, "alle": "dort"}, {"Cookie": "ho_demo=1"})[0], 400, p)
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {}, {"Sec-Fetch-Site": "cross-site"})[0], 403)

    def test_5_oberflaeche_und_hilfe(self):
        text = webtext.lesen("app.js")
        self.assertIn('(n === "sync" && !MIT_SYNC.includes(PLATTFORM))', text)                    # nur in den lokalen Fassungen
        for stueck in ("Jetzt synchronisieren", "Dieses Gerät", "Anderes Gerät", "Wie synchronisiere ich mehrere Geräte?"):
            self.assertIn(stueck, text)


class MonatsnachweisUmstellungImSync(Geraete):
    """Monatsnachweis ab Werk nur bei „Nur Büro“ (Entscheidung des Entwicklers 16.12.2026): Die Umstellung alter Regeln schaltet das Modul nur im
    Speicher aus. Schaltet die Person es auf einem Gerät wieder ein, gewinnt das im Sync, auch gegen ein Gerät, das erst danach aktualisiert."""

    def test_wieder_eingeschaltet_gilt_auf_allen_geraeten(self):
        alt = {k: v for k, v in konfig.STANDARD.items() if k != konfig.MONATSNACHWEIS_UMGESTELLT}
        self.a.meta_setzen("konfig", json.dumps({"versionen": [{"ab": konfig.BEGINN, "werte": {**alt, "module_aus": []}}]}))
        self.holen(self.b, self.a)                           # beide Geräte mit denselben Regeln einer älteren Fassung
        konfig.laden(self.a)
        self.assertIn(konfig.MONATSNACHWEIS, konfig.CFG["module_aus"])
        self.weiter()
        konfig.aendern({"module_aus": []}, "rueckwirkend")     # die Person schaltet es auf a wieder ein
        konfig.speichern(self.a)
        konfig.laden(self.b)                                  # b aktualisiert erst jetzt: aus, aber nur im Speicher
        self.assertIn(konfig.MONATSNACHWEIS, konfig.CFG["module_aus"])
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 0)
        for db in (self.a, self.b):
            konfig.laden(db)
            self.assertNotIn(konfig.MONATSNACHWEIS, konfig.CFG["module_aus"])

    def _alt_setzen(self, db, **werte):
        """Speichert auf db Regeln einer älteren Fassung (ohne Kennung, Monatsnachweis an), mit den angegebenen Werten."""
        alt = {k: v for k, v in konfig.STANDARD.items() if k != konfig.MONATSNACHWEIS_UMGESTELLT}
        db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": konfig.BEGINN, "werte": {**alt, "module_aus": [], **werte}}]}))

    def _a_schaltet_wieder_ein(self):
        """a und b mit denselben alten Regeln; a aktualisiert (Modul aus) und schaltet den Monatsnachweis wieder ein (Kennung gespeichert)."""
        self._alt_setzen(self.a)
        self.holen(self.b, self.a)
        konfig.laden(self.a)
        self.weiter()
        konfig.aendern({"module_aus": []}, "rueckwirkend")
        konfig.speichern(self.a)
        self.assertIn(konfig.MONATSNACHWEIS_UMGESTELLT, self.a.meta_lesen("konfig"))

    def _bleibt_an(self, db):
        """Monatsnachweis auf db an, auch nach erneutem Laden (kein erneutes Ausschalten), und die Kennung gespeichert."""
        for _ in range(2):
            konfig.laden(db)
            self.assertNotIn(konfig.MONATSNACHWEIS, konfig.CFG["module_aus"])
        self.assertIn(konfig.MONATSNACHWEIS_UMGESTELLT, db.meta_lesen("konfig"))

    def test_konflikt_dort_mit_alten_regeln_bleibt_an(self):
        # update.md Befund 2: b ändert unter der alten Fassung seine Regeln, a wählt im Konflikt „dort“
        self._a_schaltet_wieder_ein()
        self.weiter()
        self._alt_setzen(self.b, wochenstunden=30.0)
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 1)
        sync.entscheiden(self.a, "meta", "konfig", sync.DORT)
        self._bleibt_an(self.a)
        self.assertEqual(konfig.CFG["wochenstunden"], 30.0)              # die Regeln von dort gelten
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self._bleibt_an(self.b)

    def test_neuere_alte_regeln_bleibt_an(self):
        # b kennt die Regeln von a schon und speichert danach alte ohne Kennung: a übernimmt sie, behält aber die Umstellung als eigene Änderung
        self._a_schaltet_wieder_ein()
        self.holen(self.b, self.a)
        self.weiter()
        self._alt_setzen(self.b, wochenstunden=30.0)
        self.assertEqual(self.holen(self.a, self.b)["konflikte"], 0)
        self._bleibt_an(self.a)
        self.assertEqual(konfig.CFG["wochenstunden"], 30.0)
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self._bleibt_an(self.b)

    def test_eigene_ohne_kennung_uebernimmt_nichts(self):
        # Umstellung nur im Speicher: die eigenen gespeicherten Regeln tragen keine Kennung, also bleibt der fremde Text, wie er ist
        self._alt_setzen(self.a)
        self.holen(self.b, self.a)
        self.weiter()
        self._alt_setzen(self.b, wochenstunden=30.0)
        self.holen(self.a, self.b)
        self.assertEqual(self.a.meta_lesen("konfig"), self.b.meta_lesen("konfig"))

    def test_kaputte_fremde_regeln_ohne_fehler(self):
        eigen = json.dumps({"versionen": [{"ab": "1970-01-01", "werte": {konfig.MONATSNACHWEIS_UMGESTELLT: True, "module_aus": []}}]})
        for fremd in ("{}", '{"versionen": 5}', '{"versionen": [5]}', '{"versionen": [{"ab": 1, "werte": []}]}',
                      '{"versionen": [{"ab": "2026-01-01", "werte": {"module_aus": 5}}]}', "kein json"):
            with self.subTest(fremd=fremd):
                self.assertEqual(konfig.umstellung_uebernehmen(eigen, fremd), fremd)


class AppVersionImSync(unittest.TestCase):
    """funktionen.md 8.3: Die höchste App-Version eines anderen Geräts (Kopf „app“ seiner Datei) steht in geraet.json sync_app_neueste;
    nur Werte der Form JJJJMMTT.HHMM, der gemerkte Wert sinkt nie."""
    setUp, mk, tearDown = Ablauf.setUp, Ablauf.mk, Ablauf.tearDown

    def b_legt_ab(self, version: str):
        """Gerät B legt seine Datei mit der App-Version „version“ im Kopf ab (Tag geändert, damit die Datei neu ist)."""
        self.b.tag_setzen(date(2033, 5, 2), len(version), 0, "", "")
        with mock.patch.object(sicherung, "VERSION", version):
            sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)

    def neueste(self) -> str:
        """Gerät A gleicht ab und liefert seinen gemerkten Wert."""
        sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        return sicherung.geraet_lesen(self.oa)["sync_app_neueste"]

    def test_neuere_app_version_gemerkt(self):
        self.b_legt_ab("20991231.2359")
        self.assertEqual(self.neueste(), "20991231.2359")
        self.assertEqual(self.neueste(), "20991231.2359")                         # Datei unverändert: der gemerkte Wert bleibt
        self.b_legt_ab("20200101.0000")
        self.assertEqual(self.neueste(), "20991231.2359")                         # nie kleiner

    def test_fremde_app_version_unsinn(self):
        for unsinn in ("<script>", "99999999.9999x", "2" * 500, "", "20991231.2359 "):
            with self.subTest(unsinn=unsinn[:20]):
                self.b_legt_ab(unsinn)
                self.assertEqual(self.neueste(), "")


class StartwerteImKonflikt(unittest.TestCase):
    """R6, OB 6.10: Die Konfliktliste zeigt Startwerte lesbar statt als JSON-Text."""

    def test_lesbar(self):
        sw = {"ab": "2025-06-16", "ho_min": 18000, "dst_min": 14400, "urlaub": 12, "gleittage": 3, "krank": 4, "kind_krank": 0, "gleitzeit_min": 750, "freizeit_min": 0}
        self.assertEqual(sync.inhalt_text("meta", "startwerte", {"v": json.dumps(sw)}),
                         "ab 16.06.2025: HO 300:00, Büro 240:00, Urlaub 12, Gleittage 3, Krank 4, Kind krank 0, Gleitzeit +12:30")
        sw.update(gleitzeit_min=-195, ab="2028-02-29")
        self.assertTrue(sync.inhalt_text("meta", "startwerte", {"v": json.dumps(sw)}).endswith("Gleitzeit -03:15"))
        self.assertTrue(sync.inhalt_text("meta", "startwerte", {"v": json.dumps(sw)}).startswith("ab 29.02.2028:"))

    def test_kaputt_und_geloescht(self):
        self.assertEqual(sync.inhalt_text("meta", "startwerte", {"v": "kaputt"}), sync.STARTWERTE_UNLESBAR)
        self.assertEqual(sync.inhalt_text("meta", "startwerte", None), "kein Eintrag (gelöscht)")


if __name__ == "__main__":
    unittest.main()


class EinSyncZurZeit(unittest.TestCase):
    """Review 18.11.2026: Automatik, Zurückkehren in die App und „Jetzt synchronisieren“ liefen ohne Sperre gleichzeitig."""
    def test_zweiter_sync_wartet(self):
        ordner = tempfile.mkdtemp()
        sicherung.passwort_setzen(ordner, PASSWORT)
        db = Db(os.path.join(ordner, "z.db"), sicherung.geraet_lesen(ordner)["geraet"])
        ziel = TestZiel("lokal")
        sync._SCHLOSS.acquire()
        try:
            t = threading.Thread(target=sync.synchronisieren, args=(db, ordner, ziel))
            t.start()
            t.join(0.5)
            self.assertTrue(t.is_alive())                                        # wartet auf den laufenden Sync
        finally:
            sync._SCHLOSS.release()
        t.join(20)
        self.assertFalse(t.is_alive())
        self.assertTrue(sicherung.geraet_lesen(ordner)["abgleich"]["ok"])


class ZurueckkehrenBleibtStill(unittest.TestCase):
    """Review 18.11.2026: Zurückkehren in die App ohne Netz oder ohne Speicherort machte die Wolke rot. Mit automatik bleibt es still wie im Hintergrund."""
    setUp, tearDown, js = Schnittstelle.setUp, Schnittstelle.tearDown, Schnittstelle.js

    @classmethod
    def setUpClass(cls):
        """Senkt die Schlüssel-Runden und startet einen Server ohne Sync-Ziel."""
        cls.runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)             # ohne Ordner, Server, Freigabe und GitHub
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stellt die Schlüssel-Runden wieder her, hält den Server an und schließt ihn."""
        sicherung.RUNDEN = cls.runden
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_ohne_speicherort(self):
        self.js("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})
        s, d = self.js("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual((s, d["letzter"]), (200, None))                         # nichts eingerichtet: kein roter Stand
        s, d = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual(s, 400)                                                 # von Hand: Meldung, dass nichts eingerichtet ist
        self.assertTrue(d["fehler"])


class ModulAbgeschaltetText(unittest.TestCase):
    """Runde 2.2 (Wege-Texte nach AU 7): Der Text nennt den Weg zum Schalter, wie ihn die Einstellungen heute zeigen."""

    def test_weg_zum_schalter(self):
        self.assertEqual(sync.ABGESCHALTET, "Das Synchronisieren ist abgeschaltet (Einstellungen → Module und Profile).")


class ZweiDurchgaenge(unittest.TestCase):
    """funktionen.md 8.3: Erst alle Dateien der anderen Geräte lesen und prüfen, dann zusammenführen. Kommt eine Datei aus einer neueren App
    (Format über sync.FORMAT), wird nichts zusammengeführt und die eigene Datei nicht abgelegt; sonst bliebe ein halb zusammengeführter Stand."""
    setUp, mk, tearDown = Ablauf.setUp, Ablauf.mk, Ablauf.tearDown

    def geraet_c(self):
        """Ein drittes Gerät mit der höchsten Kennung: Seine Datei kommt im Ordner nach der von B."""
        oc = self.mk(os.path.join(self.t.name, "c"))
        sicherung.geraet_aendern(oc, geraet="f" * 16)
        sicherung.passwort_setzen(oc, PASSWORT)
        return Db(os.path.join(oc, "zeiterfassung.db"), "f" * 16), oc

    def test_neueres_format_fuehrt_nichts_zusammen(self):
        c, oc = self.geraet_c()
        self.b.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        c.tag_setzen(DI, 0, 480, "", "")
        with mock.patch.multiple(sync, FORMAT=sync.FORMAT + 1, FORMAT_OHNE_LEEREN_ANSPRUCH=sync.FORMAT + 1):
            sync.synchronisieren(c, oc, self.ziel, PASSWORT)
        r = sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        self.assertEqual((r["ok"], r["fehler"], r["uebernommen"]), (False, sync.ZU_NEU, 0))
        self.assertEqual(self.a.tage(2033), [])                                     # auch B (gut, vor C gelesen) ist nicht übernommen
        self.assertNotIn(sicherung.sync_name(sicherung.geraet_lesen(self.oa)["geraet"]), self.ziel.sync_namen())
        self.assertEqual(sicherung.geraet_lesen(self.oa)["abgleich_gelesen"], {})   # nichts als gelesen gemerkt: Der nächste Lauf liest B neu
        c.tag_setzen(MI, 0, 480, "", "")
        sync.synchronisieren(c, oc, self.ziel, PASSWORT)                            # C ist aktualisiert und schreibt das heutige Format
        r = sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        self.assertTrue(r["ok"], r["fehler"])
        self.assertEqual(sorted(t.datum for t in self.a.tage(2033)), [MO, DI, MI])

    def test_andere_fehler_bleiben_je_datei(self):
        """Eine unlesbare Datei (kein Format-Problem) hält die anderen nicht auf, wie vor den zwei Durchgängen."""
        c, oc = self.geraet_c()
        self.b.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.ziel.ablegen(sicherung.sync_name("f" * 16), b"kaputt")
        r = sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        self.assertFalse(r["ok"])
        self.assertEqual([t.datum for t in self.a.tage(2033)], [MO])


class UebersprungeneSaetze(unittest.TestCase):
    """U1: Sätze eines anderen Geräts, die das Zusammenführen überspringt (Zähler dieses Geräts, den es nie vergeben hat), zählen je Datei.
    Der Zähler steht im Ergebnis, solange der Abdruck der Datei gleich bleibt (Merkliste sync_uebersprungen in geraet.json)."""
    setUp, mk, tearDown = Ablauf.setUp, Ablauf.mk, Ablauf.tearDown

    def b_legt_unehrlich_ab(self, tag=MO):
        """B legt eine Datei ab, in der der Tag „tag“ einen Zähler von A über sync.FASSUNG_RAND trägt (so zählt kein ehrliches Gerät)."""
        self.b.tag_setzen(tag, 480, 0, "", "")
        a_geraet, echt = self.a.geraet, self.b.saetze

        def unehrlich():
            """Die Sätze von B, ein Tag mit dem zu hohen Zähler von A."""
            return {k: ({**s, "fassung": {**s["fassung"], a_geraet: sync.FASSUNG_RAND + 1}} if k == ("tag", tag.isoformat()) else s) for k, s in echt().items()}
        with mock.patch.object(self.b, "saetze", unehrlich):
            sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)

    def lauf(self) -> dict:
        """A synchronisiert -> Ergebnis."""
        return sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)

    def test_zusammenfuehren_zaehlt(self):
        self.b.tag_setzen(MO, 480, 0, "", "")
        fremd = sync.paket_lesen(sync.paket(self.b))
        fremd[("tag", MO.isoformat())]["fassung"][self.a.geraet] = sync.FASSUNG_RAND + 1
        self.assertEqual(sync.zusammenfuehren(self.a, fremd)["uebersprungen"], 1)

    def test_zaehler_bleibt_bei_gleicher_datei(self):
        self.b_legt_unehrlich_ab()
        self.assertEqual(self.lauf()["uebersprungen"], 1)
        self.assertEqual(self.lauf()["uebersprungen"], 1)                          # Datei unverändert („unverändert“-Zweig): gemerkter Zähler
        self.assertEqual(self.a.tage(2033), [])
        merk = sicherung.geraet_lesen(self.oa)["sync_uebersprungen"]
        self.assertEqual([v["zahl"] for v in merk.values()], [1])

    def test_neue_datei_wird_neu_gezaehlt(self):
        self.b_legt_unehrlich_ab()
        self.lauf()
        self.b.tag_setzen(DI, 0, 480, "", "")                                       # B legt eine neue, ehrliche Datei ab
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.assertEqual(self.lauf()["uebersprungen"], 0)
        self.assertEqual(sicherung.geraet_lesen(self.oa)["sync_uebersprungen"], {})

    def test_ohne_ueberspringen_null(self):
        self.b.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.assertEqual(self.lauf()["uebersprungen"], 0)

    def test_neu_lesen_und_werkseinstellungen_leeren(self):
        for leeren in (sicherung.sync_neu_lesen, sicherung.geraet_zuruecksetzen):
            with self.subTest(leeren=leeren.__name__):
                sicherung.geraet_aendern(self.oa, sync_uebersprungen={"x": {"abdruck": "0" * 64, "zahl": 3}})
                leeren(self.oa)
                self.assertEqual(sicherung.geraet_lesen(self.oa)["sync_uebersprungen"], {})

    def test_andere_ziele_bleiben(self):
        anders = {"netz:abgleich-x.zsich": {"abdruck": "0" * 64, "zahl": 2}}
        sicherung.geraet_aendern(self.oa, sync_uebersprungen=anders)
        self.b_legt_unehrlich_ab()
        self.lauf()
        merk = sicherung.geraet_lesen(self.oa)["sync_uebersprungen"]
        self.assertEqual(merk["netz:abgleich-x.zsich"], anders["netz:abgleich-x.zsich"])
        self.assertEqual(len(merk), 2)

    def test_kaputte_merkliste(self):
        """Eine beschädigte geraet.json (falscher Typ, schiefe Einträge) lässt den Lauf nicht scheitern und zählt nichts Erfundenes."""
        self.b_legt_unehrlich_ab()
        self.lauf()
        name, echt = next(iter(sicherung.geraet_lesen(self.oa)["sync_uebersprungen"].items()))
        for kaputt in ("kaputt", [1], {name: "x"}, {name: {"abdruck": None, "zahl": "9"}}, {name: {"zahl": -5}}, {name: {"abdruck": [], "zahl": True}},
                       {name: {"abdruck": echt["abdruck"], "zahl": sync.MAX_SAETZE + 1}}):
            with self.subTest(kaputt=kaputt):
                sicherung.geraet_aendern(self.oa, sync_uebersprungen=kaputt)
                r = self.lauf()
                self.assertTrue(r["ok"], r["fehler"])
                self.assertEqual(r["uebersprungen"], 0)                         # Datei unverändert, gemerkter Wert unbrauchbar: nichts erfunden
        sicherung.geraet_aendern(self.oa, sync_uebersprungen={name: echt})
        self.assertEqual(self.lauf()["uebersprungen"], 1)                         # Gegenprobe: ein heiler Eintrag gilt

    def test_fehler_ergebnis_hat_feld(self):
        """Auch das Ergebnis eines gescheiterten Laufs hat das Feld (gleiche Form für die Oberfläche)."""
        sicherung.geraet_aendern(self.oa, schluessel="")
        with self.assertRaises(ValueError):
            self.lauf()
        self.assertEqual(sicherung.geraet_lesen(self.oa)["abgleich"]["uebersprungen"], 0)


class ZuTunZielSync(unittest.TestCase):
    """Runde 2.1 T-Py Teil B: Die Einträge der Synchronisierung in „Zu tun“ führen auf die Seite #/sync (die Oberfläche heißt seit T-Web so)."""

    def test_ziel(self):
        from kern import zutun
        stand = {"ziel": {"eingerichtet": True, "art": "drive"}, "passwort": False, "server_anmeldung": {"fehler": "anmeldung"},
                 "letzter": {"ok": False, "zeit": "2033-01-01T08:00:00"}, "konflikte": [{}]}
        eintraege = zutun._sync(date(2033, 5, 2), stand) + zutun._sync(date(2033, 5, 2), {**stand, "letzter": {"ok": True, "zeit": "2033-01-01T08:00:00"}})
        self.assertEqual({e["ziel"] for e in eintraege}, {"#/sync"})
        self.assertEqual(len({e["id"] for e in eintraege}), 5)


class AnsparenAutoImSync(Geraete):
    """Der beim früheren Ansparen von Hand gemerkte automatische Übertrag („ansparen_auto_<Vorjahr>“) wandert seit Format 5 mit (Phase 2, Schuld B).
    Die App schreibt ihn nicht mehr (Frist statt Ansparen), Daten und Sync-Dateien mit ihm bleiben aber lesbar und werden weiter geprüft.
    Ältere Geräte lesen Dateien mit Format 5 ohnehin nicht (ZU_NEU), also bricht der Schlüssel dort nichts."""

    def angespart(self, db):
        """Altbestand: Konto 2027 mit 5 Tagen und der damals gemerkte automatische Übertrag 7 (wie es das Ansparen von Hand schrieb)."""
        db.konto_setzen(2027, 5)
        db.meta_setzen("ansparen_auto_2027", "7")

    def test_rundlauf_und_loeschen(self):
        """Der Schlüssel steht im Paket, liest sich unverändert zurück; ein Löschen auf A kommt als Löschung auf B an."""
        self.angespart(self.a)
        saetze = sync.paket_lesen(sync.paket(self.a))
        self.assertEqual(saetze[("meta", "ansparen_auto_2027")]["wert"], {"v": "7"})
        self.holen(self.b, self.a)
        self.weiter()
        self.a.meta_loeschen("ansparen_auto_2027")
        self.holen(self.b, self.a)
        self.assertIsNone(self.b.meta_lesen("ansparen_auto_2027"))

    def test_altbestand_ohne_stempel_geht_als_alt_mit(self):
        """Ein Wert aus der Zeit, als der Schlüssel noch nicht mitwanderte (ohne Eintrag im Protokoll), gilt als Fassung ALT und wandert mit."""
        with self.a._c() as c:
            c.execute("INSERT INTO meta (k,v) VALUES (?,?)", ("ansparen_auto_2027", "6.5"))
        self.assertEqual(self.a.saetze()[("meta", "ansparen_auto_2027")]["fassung"], {ALT: 1})
        self.holen(self.b, self.a)
        self.assertEqual(self.b.meta_lesen("ansparen_auto_2027"), "6.5")

    def test_ungueltiger_wert_wird_abgelehnt(self):
        """Keine Zahl, nicht endlich, außerhalb von ±URLAUB_MAX oder ein fremdes Jahr-Format: Die Datei des anderen Geräts gilt als ungültig."""
        self.angespart(self.a)
        gut = json.loads(sync.paket(self.a))
        for schluessel, wert in (("ansparen_auto_2027", "kaputt"), ("ansparen_auto_2027", "nan"), ("ansparen_auto_2027", "inf"),
                                 ("ansparen_auto_2027", "100000"), ("ansparen_auto_27", "7")):
            with self.subTest(schluessel=schluessel, wert=wert):
                d = json.loads(json.dumps(gut))
                s = next(s for s in d["saetze"] if s["schluessel"] == "ansparen_auto_2027")
                s["schluessel"], s["wert"] = schluessel, {"v": wert}
                with self.assertRaises(sync.SyncFehler) as f:
                    sync.paket_lesen(json.dumps(d).encode())
                self.assertEqual(str(f.exception), sync.UNGUELTIG)

    def test_konfliktliste_lesbar(self):
        """In der Konfliktliste steht der gemerkte Übertrag mit Jahr und Tagen, nicht als „Familientage“ oder „an“/„aus“."""
        self.assertEqual(sync.titel("meta", "ansparen_auto_2027"), "Übertrag beim Ansparen 2027")
        for v, text in (("1", "automatisch 1 Tag"), ("0", "automatisch 0 Tage"), ("6.5", "automatisch 6,5 Tage")):
            with self.subTest(v=v):
                self.assertEqual(sync.inhalt_text("meta", "ansparen_auto_2027", {"v": v}), text)


class FormatInDerDoku(unittest.TestCase):
    """Die Doku nennt das aktuelle Sync-Format (sync.FORMAT), damit ältere Geräte und „bitte aktualisieren“ nachvollziehbar bleiben."""

    WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # WEITERGABE.md wird in der Weitergabe-Kopie zur README (weitergabe_bauen); dort gibt es die Datei selbst nicht.
    WEITERGABE = "WEITERGABE.md" if os.path.exists(os.path.join(WURZEL, "WEITERGABE.md")) else "README.md"
    DATEIEN = ("README.md", WEITERGABE, "DESKTOP.md", "ENTWICKLER.md", os.path.join("mobil", "README.md"))

    def test_doku_nennt_aktuelles_format(self):
        """Jede Doku-Datei mit Sync-Format-Angaben nennt „Format <sync.FORMAT>“."""
        for name in self.DATEIEN:
            with self.subTest(datei=name), open(os.path.join(self.WURZEL, name), encoding="utf-8") as f:
                self.assertRegex(f.read(), rf"Format {sync.FORMAT}\b")

    def test_weitergabe_nennt_dienstbefreiung(self):
        """Die Weitergabe-Doku erklärt die Art Dienstbefreiung (ganzer Tag und stundenweise)."""
        with open(os.path.join(self.WURZEL, self.WEITERGABE), encoding="utf-8") as f:
            self.assertIn("Dienstbefreiung gibt es als ganzen Tag", f.read())


class KonfliktTexteAusblendenUndTagesfelder(unittest.TestCase):
    """Konfliktliste: Ausblenden-Einträge und Tagesfelder haben eigene lesbare Texte (Lesefund 27.12.2026)."""
    TAG = {"ho": 450, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0, "befreit": 0}

    def test_titel_ausblenden_nicht_familientage(self):
        """zutun_aus_, zutun_spaeter_ und pruefen_ignoriert_ fallen nicht auf „Familientage“ zurück."""
        for k in ("zutun_aus_abc-1", "zutun_spaeter_abc-1", "pruefen_ignoriert_" + "ab" * 8):
            with self.subTest(k=k):
                self.assertNotIn("Familientage", sync.titel("meta", k))

    def test_inhalt_ausblenden_lesbar(self):
        """Ausblenden zeigt Wort und deutsches Datum; ein unlesbares Datum bleibt roh."""
        self.assertEqual(sync.inhalt_text("meta", "zutun_aus_abc-1", {"v": "1"}), "Nicht mehr zeigen")
        self.assertEqual(sync.inhalt_text("meta", "zutun_spaeter_abc-1", {"v": "2026-12-30"}), "später ab 30.12.2026")
        self.assertEqual(sync.inhalt_text("meta", "zutun_spaeter_abc-1", {"v": "kaputt"}), "später ab kaputt")
        self.assertEqual(sync.inhalt_text("meta", "pruefen_ignoriert_" + "ab" * 8, {"v": "1"}), "ignoriert")

    def test_inhalt_tag_zeigt_abweichende_felder(self):
        """Freigabe, Uhrzeiten, Pause und Attest machen die Zeilen „hier“ und „dort“ unterscheidbar."""
        grund = sync.inhalt_text("tag", "2033-05-02", self.TAG)
        for feld, wert in (("freigabe", 1), ("kommen", 480), ("pause", 30), ("attest", "2033-05-09")):
            with self.subTest(feld=feld):
                anders = sync.inhalt_text("tag", "2033-05-02", {**self.TAG, feld: wert, **({"gehen": 960} if feld == "kommen" else {})})
                self.assertNotEqual(anders, grund)
        self.assertEqual(grund, "Homeoffice 07:30")
        self.assertIn("08:00", sync.inhalt_text("tag", "2033-05-02", {**self.TAG, "kommen": 480, "gehen": 960}))
