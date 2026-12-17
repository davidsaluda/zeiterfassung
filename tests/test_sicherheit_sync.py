# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit der Synchronisierung (Funde der Prüfung vom 19.11.2026, Bereich „sync-krypto“): Zähler nach dem Wiederherstellen,
gemerkte Schlüssel nach einem Passwortwechsel, Regeln einer neueren Version, Grenze der Fassung, Sicherung vor der Synchronisierung,
Zeitlimit für den eigenen Server, Zurücksetzen der Gerätedatei und Koppeln neben einem eigenen Server.
Alle Daten sind erfunden, die Passwörter stehen nur für diese Tests hier.
Sync-Routen am laufenden Dienst (Ablage, Kopplung, Geräte) prüft tests/test_sicherheit_sync_dienst.py."""
import hashlib
import http.server
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import unittest.mock
from datetime import date, datetime

from daten import sync
from daten import konfig
from daten import sicherung
from daten.db import Db
import server
from tests.vorlage import SERVER_TAKT
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen

PASSWORT, NEU = "Sync-Test-2033", "Sync-Neu-2033"
MO, DI = date(2033, 5, 2), date(2033, 5, 3)


class ZweiGeraete(unittest.TestCase):
    """Zwei Geräte mit eigenem Datenordner und einem gemeinsamen Ziel; beide kennen einander schon."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und richtet zwei Geräte an einem gemeinsamen Ziel ein, die zweimal synchronisieren."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ziel = TestZiel("drive")
        (self.a, self.oa), (self.b, self.ob) = self.geraet("a"), self.geraet("b")
        for _ in range(2):
            self.ab(self.a, self.oa, PASSWORT)
            self.ab(self.b, self.ob, PASSWORT)

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her, setzt die Einstellungen zurück und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self.runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def geraet(self, name):
        """Neues Gerät mit Datenordner und Sync-Passwort."""
        return testhilfen.geraet_anlegen(self.t.name, name, PASSWORT, "zeiterfassung.db")

    def ab(self, db, ordner, passwort=None):
        """Eine Synchronisierung dieses Geräts mit dem gemeinsamen Ziel."""
        return sync.synchronisieren(db, ordner, self.ziel, passwort)

    @staticmethod
    def ho(db, d):
        """Homeoffice-Minuten des Tages d (None, wenn es ihn nicht gibt)."""
        s = db.saetze().get(("tag", d.isoformat()))
        return s["wert"]["ho"] if s and s["wert"] else None

    def kopie(self, db):
        """Sicherung der Datenbank als Datei (wie im Ordner „sicherung“)."""
        pfad = os.path.join(self.t.name, f"kopie-{time.monotonic_ns()}.db")
        db._kopieren(db.pfad, pfad)
        return pfad


class WiederherstellenBehaeltZaehler(ZweiGeraete):
    """Fund „Wiederherstellen setzt die Zähler dieses Geräts zurück“: Eine neue Eingabe nach dem Einspielen darf bei der Synchronisierung nicht still verloren gehen."""

    def test_neue_eingabe_nach_wiederherstellen_bleibt(self):
        self.a.tag_setzen(MO, 100, 0, "", "")
        sich = self.kopie(self.a)
        self.a.tag_setzen(MO, 200, 0, "", "")
        self.a.tag_setzen(MO, 300, 0, "", "")
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        sicherung.sync_neu_lesen(self.oa)                   # wie nach jedem Wiederherstellen in der App
        self.a.wiederherstellen(sich, os.path.join(self.oa, "sicherung"))
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        self.ab(self.a, self.oa)
        self.assertEqual((self.ho(self.a, MO), self.ho(self.b, MO)), (480, 480))

    def test_ohne_neue_eingabe_gilt_der_eingespielte_stand_ueberall(self):
        """Kein stilles Auseinanderlaufen: Nach dem Einspielen liest das Gerät die Dateien der anderen neu. Seit Sync-Fund 5 (08.12.2026)
        gewinnt dabei der eingespielte Stand und geht an die anderen Geräte, statt deren neueren Stand zurückzuholen."""
        self.a.tag_setzen(MO, 100, 0, "", "")
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        sich = self.kopie(self.a)
        self.b.tag_setzen(MO, 999, 0, "", "")
        self.ab(self.b, self.ob)
        self.ab(self.a, self.oa)
        g = sicherung.geraet_lesen(self.oa)
        with open(sich, "rb") as f:
            roh = sicherung.packen(f.read(), "sqlite", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"])
        sicherung.wiederherstellen(self.a, self.oa, roh)
        self.assertEqual(self.ho(self.a, MO), 100)
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        self.assertEqual((self.ho(self.a, MO), self.ho(self.b, MO)), (100, 100))

    def test_zaehler_steigt_ueber_den_stand_vor_dem_einspielen(self):
        """Auch zweimal hintereinander und nach dem Zurücksetzen mit einer leeren Datenbank (Werkseinstellungen)."""
        self.a.tag_setzen(MO, 100, 0, "", "")
        sich = self.kopie(self.a)
        for minuten in (200, 300, 400):
            self.a.tag_setzen(DI, minuten, 0, "", "")
        ordner = os.path.join(self.oa, "sicherung")
        self.a.wiederherstellen(sich, ordner)
        self.a.wiederherstellen(sich, ordner)
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.assertEqual(self.a.saetze()[("tag", MO.isoformat())]["fassung"][self.a.geraet], 4)     # höchster Zähler davor: 3 (DI)
        leer = os.path.join(self.t.name, "leer.db")
        Db(leer)
        self.a.wiederherstellen(leer, ordner)
        self.a.tag_setzen(DI, 60, 0, "", "")
        self.assertEqual(self.a.saetze()[("tag", DI.isoformat())]["fassung"][self.a.geraet], 5)

    def test_entscheiden_zaehlt_ueber_den_stand_vor_dem_einspielen(self):
        self.a.tag_setzen(MO, 100, 0, "", "")
        sich = self.kopie(self.a)
        for minuten in (200, 300, 400):
            self.a.tag_setzen(DI, minuten, 0, "", "")
        self.a.wiederherstellen(sich, os.path.join(self.oa, "sicherung"))
        fremd = {("tag", MO.isoformat()): {"wert": {"ho": 60, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0},
                                           "zeit": "", "geraet": "e" * 16, "fassung": {"e" * 16: 1}, "geloescht": False}}
        self.assertEqual(sync.zusammenfuehren(self.a, fremd)["konflikte"], 1)
        sync.entscheiden(self.a, "tag", MO.isoformat(), sync.HIER)
        self.assertEqual(self.a.saetze()[("tag", MO.isoformat())]["fassung"][self.a.geraet], 4)

    def test_untergrenze_wandert_nicht_mit(self):
        """Die Untergrenze gilt nur auf diesem Gerät: Sie steht nicht in der Sync-Datei."""
        sich = self.kopie(self.a)
        self.a.tag_setzen(MO, 100, 0, "", "")
        self.a.wiederherstellen(sich, os.path.join(self.oa, "sicherung"))
        self.assertFalse(any(k[0] == "meta" and "zaehler" in k[1] for k in sync.paket_lesen(sync.paket(self.a))))


class PasswortwechselVergisstAlteSchluessel(ZweiGeraete):
    """Fund „Passwortwechsel nach Geräteverlust wirkt nicht“: Nach einem neuen Passwort öffnet der Schlüssel eines verlorenen Geräts nichts mehr."""

    def test_alter_schluessel_oeffnet_nach_neuem_passwort_nichts(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        verloren = sicherung.geraet_lesen(self.ob)                # was der Finder des Geräts B in geraet.json liest
        sicherung.passwort_setzen(self.oa, NEU)
        sicherung.passwort_setzen(self.ob, NEU)
        self.assertEqual(sicherung.geraet_lesen(self.oa)["fremde"], {})
        fassung = {g: 10 ** 6 for g in (self.a.geraet, self.b.geraet, "f" * 16)}
        boese = {"format": sync.FORMAT, "geraet": "f" * 16, "saetze": [{"art": "tag", "schluessel": MO.isoformat(), "wert": None,
                                                                            "zeit": "2033-05-02T10:00:00", "geraet": "f" * 16, "fassung": fassung}]}
        self.ziel.dateien[sicherung.sync_name("f" * 16)] = sicherung.packen(json.dumps(boese).encode(), "abgleich", bytes.fromhex(verloren["schluessel"]),
                                                                               bytes.fromhex(verloren["salz"]), verloren["runden"], "f" * 16)
        r = self.ab(self.a, self.oa)
        self.assertEqual(r["uebernommen"], 0)
        self.assertGreaterEqual(r["gesperrt"], 1)
        self.assertEqual(self.ho(self.a, MO), 480)

    def test_mit_dem_neuen_passwort_geht_es_weiter(self):
        sicherung.passwort_setzen(self.oa, NEU)
        sicherung.passwort_setzen(self.ob, NEU)
        self.ab(self.b, self.ob)
        self.b.tag_setzen(MO, 300, 0, "", "")
        self.ab(self.b, self.ob, NEU)
        self.assertTrue(self.ab(self.a, self.oa, NEU)["ok"])
        self.assertEqual(self.ho(self.a, MO), 300)

    def test_geraet_mit_altem_passwort_traegt_die_loeschung_nicht_weiter(self):
        """Fund „ein Gerät mit noch altem Passwort trägt eine vergiftete Löschung später doch weiter“: B übernimmt sie nicht (Zähler von B zu hoch)."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        verloren = sicherung.geraet_lesen(self.ob)
        sicherung.passwort_setzen(self.oa, NEU)                    # nur A hat schon das neue Passwort
        fassung = {g: 10 ** 6 for g in (self.a.geraet, self.b.geraet, "f" * 16)}
        boese = {"format": sync.FORMAT, "geraet": "f" * 16, "saetze": [{"art": "tag", "schluessel": MO.isoformat(), "wert": None,
                                                                            "zeit": "2033-05-02T10:00:00", "geraet": "f" * 16, "fassung": fassung}]}
        self.ziel.dateien[sicherung.sync_name("f" * 16)] = sicherung.packen(json.dumps(boese).encode(), "abgleich", bytes.fromhex(verloren["schluessel"]),
                                                                               bytes.fromhex(verloren["salz"]), verloren["runden"], "f" * 16)
        self.ab(self.b, self.ob)
        sicherung.passwort_setzen(self.ob, NEU)
        self.ab(self.b, self.ob)
        self.ab(self.a, self.oa, NEU)
        self.assertEqual((self.ho(self.a, MO), self.ho(self.b, MO)), (480, 480))

    def test_laufender_sync_bringt_vergessene_schluessel_nicht_zurueck(self):
        """Fund „Wettlauf“: Setzt die Person während einer Synchronisierung ein neues Passwort, bleiben die alten gemerkten Schlüssel vergessen."""
        self.b.tag_setzen(MO, 300, 0, "", "")                    # neue Datei von B, sonst liest A sie gar nicht
        self.ab(self.b, self.ob)
        sicherung.geraet_aendern(self.oa, fremde={"aa" * 16: "bb" * 64})     # ein alter Schlüssel, die Datei von B braucht das Passwort
        lesen = self.ziel.lesen

        def lesen_mit_wechsel(name):
            """Mitten im Lauf: neues Passwort auf diesem Gerät."""
            sicherung.passwort_setzen(self.oa, NEU)
            return lesen(name)
        self.ziel.lesen = lesen_mit_wechsel
        self.ab(self.a, self.oa, PASSWORT)
        self.assertNotIn("aa" * 16, sicherung.geraet_lesen(self.oa)["fremde"])
        sicherung.auspacken(self.ziel.dateien[sicherung.sync_name(self.a.geraet)], passwort=PASSWORT)   # Schlüssel und Salz der Datei passen zusammen


class SyncDateiGebunden(ZweiGeraete):
    """Sicherheit Nr. 8: Wer den Speicherort betreibt, kann Dateien umbenennen oder alte wieder einspielen. Eine Datei gilt nur unter dem Namen
    ihres Geräts (kopf["geraet"]), und eine ältere ändert Stand und Zustand des Geräts nicht (Inhalte schützen ohnehin die Fassungen je Eintrag)."""

    ALT = "2020-01-01T00:00:00"

    def b_datei(self, abgemeldet: bool, erstellt: str) -> bytes:
        """Eine echte Sync-Datei von Gerät b (mit seinem Schlüssel) mit Zeitpunkt erstellt."""
        g = sicherung.geraet_lesen(self.ob)
        return sicherung.packen(sync.paket(self.b, abgemeldet=abgemeldet), "abgleich", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]),
                                g["runden"], g["geraet"], erstellt)

    def namen_bei_a(self) -> dict:
        """Die anderen Geräte, wie a sie zeigt: Name der Sync-Datei -> abgemeldet."""
        return {x["name"]: x["abgemeldet"] for x in sync.andere_geraete(sicherung.geraet_lesen(self.oa))}

    def test_umbenannte_datei_gilt_nicht(self):
        """Die Datei von b unter dem Namen eines anderen Geräts: ungültig, das Gerät erscheint nicht in der Liste."""
        falsch = sicherung.sync_name("f" * 16)
        self.ziel.dateien[falsch] = self.ziel.dateien[sicherung.sync_name(sicherung.geraet_lesen(self.ob)["geraet"])]
        ergebnis = self.ab(self.a, self.oa, PASSWORT)
        self.assertEqual(ergebnis["fehler"], sync.UNGUELTIG)
        self.assertNotIn(falsch, self.namen_bei_a())

    def test_aeltere_abmeldung_aendert_den_zustand_nicht(self):
        """b ist aktiv; eine wieder eingespielte ältere Datei mit „abgemeldet“ lässt b aktiv und seinen Stand unverändert."""
        name = sicherung.sync_name(sicherung.geraet_lesen(self.ob)["geraet"])
        self.assertEqual(self.namen_bei_a()[name], False)
        stand = sync._gemerkte_geraete(sicherung.geraet_lesen(self.oa))[name]["erstellt"]
        self.ziel.dateien[name] = self.b_datei(True, self.ALT)
        self.ab(self.a, self.oa, PASSWORT)
        self.assertEqual(self.namen_bei_a()[name], False)
        self.assertEqual(sync._gemerkte_geraete(sicherung.geraet_lesen(self.oa))[name]["erstellt"], stand)

    def test_stand_je_ziel(self):
        """Der Zustand gilt je Ziel: b hat sich am zweiten Ziel abgemeldet, am ersten danach noch neuer geschrieben. Die Abmeldedatei am zweiten Ziel
        ist älter als der Stand am ersten, aber die neueste dort: b gilt am zweiten Ziel als abgemeldet."""
        zweites = TestZiel("drive")
        zweites.merk = "netz:"
        name = sicherung.sync_name(sicherung.geraet_lesen(self.ob)["geraet"])
        zweites.dateien[name] = self.b_datei(False, "2030-01-01T10:00:00")
        sync.synchronisieren(self.a, self.oa, zweites, PASSWORT)
        zweites.dateien[name] = self.b_datei(True, "2030-01-01T11:00:00")
        self.ziel.dateien[name] = self.b_datei(False, "2030-01-01T12:00:00")
        self.ab(self.a, self.oa, PASSWORT)
        sync.synchronisieren(self.a, self.oa, zweites, PASSWORT)
        self.assertIn("netz:" + name, sicherung.geraet_lesen(self.oa)["abgleich_weg"])

    def test_neuere_abmeldung_gilt(self):
        """Gegenprobe: eine neuere Datei mit „abgemeldet“ meldet b ab."""
        name = sicherung.sync_name(sicherung.geraet_lesen(self.ob)["geraet"])
        self.ziel.dateien[name] = self.b_datei(True, "2099-01-01T00:00:00")
        self.ab(self.a, self.oa, PASSWORT)
        self.assertEqual(self.namen_bei_a()[name], True)


class RegelnEinerNeuerenVersion(ZweiGeraete):
    """Fund „Regeln vom anderen Gerät: ein unbekannter Wert eines bekannten Felds setzt alle Regeln still zurück“."""

    def regeln_von_dort(self, **werte):
        """Ein Satz „konfig“ eines anderen Geräts mit diesen Werten übernehmen."""
        v = json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {**konfig.STANDARD, "wochenstunden": 30.0, **werte}}]})
        k, e = sync.satz_pruefen({"art": "meta", "schluessel": "konfig", "wert": {"v": v}, "zeit": "2033-01-01T00:00:00", "geraet": "e" * 16, "fassung": {"e" * 16: 5}})
        sync.zusammenfuehren(self.a, {k: e})

    def test_unbekannter_homeoffice_modus(self):
        self.regeln_von_dort(ho_modus="neu")
        self.assertEqual((konfig.CFG["wochenstunden"], konfig.CFG["ho_modus"]), (30.0, konfig.STANDARD["ho_modus"]))

    def test_unbekannte_arbeitstage(self):
        self.regeln_von_dort(arbeitstage="Mo,Di,Mi,Do,Fr,Sa")
        self.assertEqual((konfig.CFG["wochenstunden"], konfig.CFG["arbeitstage"]), (30.0, konfig.STANDARD["arbeitstage"]))

    def test_unbekanntes_bundesland_und_modul(self):
        self.regeln_von_dort(bundesland="XX", module_aus=["abgleich", "neues_modul"])
        self.assertEqual((konfig.CFG["wochenstunden"], konfig.CFG["bundesland"], konfig.CFG["module_aus"]), (30.0, konfig.STANDARD["bundesland"], ["abgleich"]))

    def test_alte_notiz_vorlagen(self):
        """Regel notiz_vorlagen einer alten Version, auch kaputt (keine Liste, zu viele, kein Text, zu lang): still übersprungen, die anderen Regeln gelten."""
        for alt in (["Arzt"], "Arzt", [f"V{i}" for i in range(500)], [1], ["x" * 41]):
            with self.subTest(alt=str(alt)[:30]):
                self.regeln_von_dort(notiz_vorlagen=alt)
                konfig.laden(self.a)
                self.assertEqual(konfig.CFG["wochenstunden"], 30.0)
                self.assertNotIn("notiz_vorlagen", konfig.CFG)

    def test_eingabe_bleibt_streng(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"ho_modus": "neu"})

    def test_unendlich_in_einem_ganzzahl_feld(self):
        """Fund „inf in einem Ganzzahl-Feld“: nur dieses Feld fällt zurück, und die App startet danach wieder (laden ohne Ausnahme)."""
        self.regeln_von_dort(urlaub_tage=float("inf"))
        self.assertEqual((konfig.CFG["wochenstunden"], konfig.CFG["urlaub_tage"]), (30.0, konfig.STANDARD["urlaub_tage"]))
        konfig.laden(self.a)
        self.assertEqual(konfig.CFG["wochenstunden"], 30.0)

    def test_regeln_ohne_woerterbuch_sperren_den_start_nicht(self):
        """Gleiche Art wie „inf“: Werte einer Version als Liste statt Wörterbuch. laden fällt auf die eingebauten Regeln zurück statt abzubrechen."""
        v = json.dumps({"versionen": [{"ab": "0001-01-01", "werte": []}]})
        k, e = sync.satz_pruefen({"art": "meta", "schluessel": "konfig", "wert": {"v": v}, "zeit": "2033-01-01T00:00:00", "geraet": "e" * 16, "fassung": {"e" * 16: 5}})
        sync.zusammenfuehren(self.a, {k: e})
        konfig.laden(self.a)
        self.assertEqual(konfig.CFG, konfig.STANDARD)

    def test_unendlich_ist_keine_ganze_zahl(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"urlaub_tage": float("inf")})

    def gespeichert(self):
        """Die Werte jeder Version im gespeicherten Satz „konfig“, nach Gültig-ab."""
        return {v["ab"]: v["werte"] for v in json.loads(self.a.meta_lesen("konfig"))["versionen"]}

    def test_unbekannter_wert_wandert_weiter(self):
        """Fund „Rest vom Regel-Fund“: Ändert das ältere Gerät eine andere Regel, bleibt der neue Wert im Satz für die anderen Geräte."""
        self.regeln_von_dort(ho_modus="neu")
        konfig.aendern({"wochenstunden": 31}, "ueberall")
        konfig.speichern(self.a)
        self.assertEqual([(w["ho_modus"], w["wochenstunden"]) for w in self.gespeichert().values()], [("neu", 31.0)])

    def test_formular_mit_allen_feldern(self):
        """Die Seite „Einstellungen“ schickt alle Felder mit; nur ein abweichender Wert gilt als selbst geändert (je Modus)."""
        for modus, ab in (("ab_heute", None), ("ab_datum", "2040-01-01"), ("rueckwirkend", None), ("ueberall", None)):
            with self.subTest(modus):
                self.regeln_von_dort(ho_modus="neu")
                konfig.aendern({**konfig.CFG, "wochenstunden": 31}, modus, ab)
                konfig.speichern(self.a)
                self.assertEqual({w["ho_modus"] for w in self.gespeichert().values()}, {"neu"})

    def test_ab_datum_folgend_gilt_auch_in_spaeteren_versionen(self):
        """Zusammenführen mit dem Strang Kern: Der Modus ab_datum_folgend schreibt in jede spätere Version. Ein weitergereichter Wert desselben Felds
        darf die eigene Änderung dort beim Speichern nicht wieder überdecken; andere weitergereichte Werte bleiben."""
        self.regeln_von_dort(ho_modus="neu", neues_feld=7)
        konfig.aendern({"wochenstunden": 31}, "ab_datum", "2040-01-01")                    # die spätere Version trägt „neu“ und neues_feld mit
        konfig.aendern({"ho_modus": "ohne"}, "ab_datum_folgend", "2035-01-01")
        konfig.speichern(self.a)
        gespeichert = self.gespeichert()
        self.assertEqual([(ab, w["ho_modus"]) for ab, w in sorted(gespeichert.items())],
                         [(konfig.BEGINN, "neu"), ("2035-01-01", "ohne"), ("2040-01-01", "ohne")])
        self.assertEqual({w["neues_feld"] for w in gespeichert.values()}, {7})

    def test_eigene_aenderung_des_felds_gilt(self):
        self.regeln_von_dort(ho_modus="neu")
        konfig.aendern({"ho_modus": "ohne"}, "ueberall")
        konfig.speichern(self.a)
        self.assertEqual([w["ho_modus"] for w in self.gespeichert().values()], ["ohne"])

    def test_neue_version_traegt_den_wert_mit(self):
        self.regeln_von_dort(ho_modus="neu")
        konfig.aendern({"wochenstunden": 31})
        konfig.speichern(self.a)
        self.assertEqual([w["ho_modus"] for w in self.gespeichert().values()], ["neu", "neu"])
        konfig.aendern({"wochenstunden": 32}, "rueckwirkend")
        konfig.speichern(self.a)
        self.assertEqual([(w["ho_modus"], w["wochenstunden"]) for w in self.gespeichert().values()], [("neu", 32.0)])

    def test_version_loeschen_vergisst_ihre_werte(self):
        self.regeln_von_dort(ho_modus="neu")
        konfig.aendern({"wochenstunden": 31}, "ab_datum", "2040-01-01")
        konfig.loeschen("2040-01-01")
        konfig.speichern(self.a)
        self.assertEqual(list(self.gespeichert()), [konfig.BEGINN])

    def test_unbekanntes_feld_und_modul_wandern_weiter(self):
        self.regeln_von_dort(neues_feld=7, module_aus=["abgleich", "neues_modul"])
        konfig.aendern({"wochenstunden": 31}, "ueberall")
        konfig.speichern(self.a)
        w = self.gespeichert()[konfig.BEGINN]
        self.assertEqual((w["neues_feld"], w["module_aus"]), (7, ["abgleich", "neues_modul"]))
        self.assertEqual(konfig.CFG["module_aus"], ["abgleich"])

    def test_ohne_unbekanntes_bleibt_der_satz_gleich(self):
        """Laden und wieder Speichern ändert bekannte Regeln nicht (sonst entstünden neue Fassungen und Konflikte)."""
        konfig.aendern({"wochenstunden": 31, "arbeitstage": "Mo,Di,Mi"}, "ab_datum", "2030-01-01")
        konfig.speichern(self.a)
        vorher = self.a.meta_lesen("konfig")
        konfig.laden(self.a)
        konfig.speichern(self.a)
        self.assertEqual(self.a.meta_lesen("konfig"), vorher)


class GanzeTageImSync(unittest.TestCase):
    """Sicherheitsfund K2: Sonderurlaub und Kind krank sind ganze Tage ohne Minuten (R5). Eine Sync-Datei mit Minuten an einem solchen Tag
    ist nicht von dieser App geschrieben und wird abgelehnt; ohne Minuten bleibt sie gültig."""

    def satz(self, **wert):
        """Ein Tag-Satz eines anderen Geräts am Mo 03.02.2031 mit diesen Werten."""
        w = {"ho": 0, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0,
             **wert}
        return {"art": "tag", "schluessel": "2031-02-03", "wert": w, "zeit": "2033-01-01T00:00:00", "geraet": "e" * 16, "fassung": {"e" * 16: 5}}

    def test_ganzer_tag_mit_minuten_abgelehnt(self):
        for art in ("kind_krank", "sonderurlaub_tag"):
            for feld in ("ho", "dst"):
                with self.subTest(art=art, feld=feld), self.assertRaises(ValueError):
                    sync.satz_pruefen(self.satz(art=art, **{feld: 60}))

    def test_ganzer_tag_ohne_minuten_gueltig(self):
        for art in ("kind_krank", "sonderurlaub_tag"):
            with self.subTest(art=art):
                self.assertEqual(sync.satz_pruefen(self.satz(art=art))[1]["wert"]["art"], art)


class FassungMitGrenze(ZweiGeraete):
    """Fund „Fassung bis 10**9 angenommen, danach ohne Grenze weitergezählt“: Die eigene Datei bleibt für alle lesbar."""

    def test_satz_am_rand_wird_nicht_uebernommen(self):
        fremd = {("tag", MO.isoformat()): {"wert": None, "zeit": "", "geraet": "e" * 16, "fassung": {self.a.geraet: 10 ** 9, "e" * 16: 1}, "geloescht": True}}
        self.a.tag_setzen(MO, 100, 0, "", "")
        sync.zusammenfuehren(self.a, fremd)
        self.a.tag_setzen(MO, 200, 0, "", "")
        sync.paket_lesen(sync.paket(self.a))
        self.assertEqual(self.ho(self.a, MO), 200)

    def test_fremder_zaehler_ueber_dem_eigenen_wird_nicht_uebernommen(self):
        """Ein ehrliches Gerät kennt nie einen höheren Zähler dieses Geräts, als es selbst für den Eintrag vergeben hat."""
        self.a.tag_setzen(MO, 100, 0, "", "")
        fremd = {("tag", MO.isoformat()): {"wert": None, "zeit": "", "geraet": "e" * 16, "fassung": {self.a.geraet: 10 ** 6, "e" * 16: 1}, "geloescht": True}}
        self.assertEqual(sync.zusammenfuehren(self.a, fremd)["uebernommen"], 0)
        self.assertEqual(self.ho(self.a, MO), 100)

    def test_nach_werkseinstellungen_wird_weiter_geprueft(self):
        """Leere Datenbank nach dem Zurücksetzen: Sie kennt ihre Untergrenze. Ehrliche Einträge bis dahin kommen zurück, ein höherer Zähler nicht."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        leer = os.path.join(self.t.name, "leer.db")
        Db(leer)
        self.a.wiederherstellen(leer, os.path.join(self.oa, "sicherung"))
        wert = {"ho": 999, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0}
        boese = {("tag", DI.isoformat()): {"wert": wert, "zeit": "", "geraet": "e" * 16, "fassung": {self.a.geraet: 10 ** 6, "e" * 16: 1}, "geloescht": False}}
        sync.zusammenfuehren(self.a, boese)
        sync.zusammenfuehren(self.a, sync.paket_lesen(sync.paket(self.b)))
        self.assertEqual((self.ho(self.a, MO), self.ho(self.a, DI)), (480, None))

    def test_neu_angelegte_datenbank_holt_ihre_alten_eintraege_zurueck(self):
        """Datenbank neu angelegt, Gerätekennung geblieben: die eigenen früheren Einträge kommen von den anderen Geräten zurück."""
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.ab(self.a, self.oa)
        self.ab(self.b, self.ob)
        neu = Db(os.path.join(self.t.name, "neu.db"), self.a.geraet)
        sync.zusammenfuehren(neu, sync.paket_lesen(sync.paket(self.b)))
        self.assertEqual(self.ho(neu, MO), 480)


class SicherungVorDemSync(ZweiGeraete):
    """Fund „Sicherung vor der Synchronisierung: der Name auf die Sekunde überschreibt den Stand“."""

    def setUp(self):
        """Ersetzt die Uhr der Synchronisierung durch eine feste Zeit."""
        super().setUp()
        self.echt = sync.datetime

        class FesteUhr(datetime):
            """Immer dieselbe Sekunde."""
            @classmethod
            def now(cls, tz=None):
                """Feste Zeit."""
                return cls(2033, 5, 2, 8, 0, 0)
        sync.datetime = FesteUhr

    def tearDown(self):
        """Stellt die echte Uhr der Synchronisierung wieder her."""
        sync.datetime = self.echt
        super().tearDown()

    def kopien(self):
        """Die Sicherungen vor der Synchronisierung, älteste zuerst."""
        ordner = os.path.join(self.oa, "sicherung")
        if not os.path.isdir(ordner):                            # ohne Einspielen beim Einrichten noch keine Kopie (Fund Sync 4)
            return []
        return sorted((os.path.join(ordner, n) for n in os.listdir(ordner) if n.startswith(sync.VOR_SYNC)), key=os.path.getmtime)

    def test_zwei_sicherungen_in_einer_sekunde(self):
        vorher = set(self.kopien())                               # aus den Synchronisieren beim Einrichten
        for minuten in (100, 999):
            self.a.tag_setzen(MO, minuten, 0, "", "")
            sync.vor_sync_sichern(self.a, self.oa)
            time.sleep(0.05)
        kopien = [k for k in self.kopien() if k not in vorher]
        self.assertEqual(len(kopien), 2)
        self.assertEqual(self.ho(Db(kopien[0]), MO), 100)

    def test_aufraeumen_nach_dem_alter_nicht_nach_dem_namen(self):
        """Stand die Uhr einmal in der Zukunft, darf die neue Sicherung nicht sofort wieder gelöscht werden."""
        ordner = os.path.join(self.oa, "sicherung")
        os.makedirs(ordner, exist_ok=True)
        for n in range(5):
            pfad = os.path.join(ordner, f"{sync.VOR_SYNC}2099-01-0{n + 1}_000000.db")
            open(pfad, "wb").close()
            os.utime(pfad, (time.time() - 1000 + n, time.time() - 1000 + n))
        sync.vor_sync_sichern(self.a, self.oa)
        namen = [os.path.basename(p) for p in self.kopien()]
        self.assertEqual(len(namen), 5)
        self.assertTrue(namen[-1].startswith(f"{sync.VOR_SYNC}2033-05-02"))
        self.assertNotIn(f"{sync.VOR_SYNC}2099-01-01_000000.db", namen)


    def test_lokaler_fehler_beim_sichern_ist_kein_netzfehler(self):
        """Fund Server 24 (08.12.2026): Scheitert die Sicherung vor dem Einspielen auf diesem Gerät (Rechte, Platz), meldet der Sync das
        mit eigenem Text, versucht es nicht still wieder und spielt nichts ohne Sicherung ein."""
        self.b.tag_setzen(MO, 480, 0, "", "")
        self.ab(self.b, self.ob)

        def scheitert(*_):
            """Wie ein Sicherungsordner ohne Schreibrecht."""
            raise PermissionError(13, "kein Zugriff")
        with unittest.mock.patch.object(sync, "vor_sync_sichern", scheitert):
            with self.assertRaises(ValueError) as fehler:
                self.ab(self.a, self.oa)
        self.assertEqual(str(fehler.exception), sync.SICHERUNG_LOKAL)
        self.assertFalse(getattr(fehler.exception, "wiederholen", False))
        self.assertIsNone(self.ho(self.a, MO))

    def test_volle_platte_beim_sichern_ist_kein_netzfehler(self):
        """Nachbesserung Fund Server 24: Volle Platte oder fehlende Rechte melden sich beim Kopieren als sqlite3.OperationalError, nicht als OSError;
        auch dann eigener Text und nichts eingespielt."""
        self.b.tag_setzen(MO, 480, 0, "", "")
        self.ab(self.b, self.ob)

        def voll(*_):
            """Wie sqlite3.backup auf eine volle Platte."""
            raise sqlite3.OperationalError("database or disk is full")
        with unittest.mock.patch.object(Db, "_kopieren", voll):
            with self.assertRaises(ValueError) as fehler:
                self.ab(self.a, self.oa)
        self.assertEqual(str(fehler.exception), sync.SICHERUNG_LOKAL)
        self.assertIsNone(self.ho(self.a, MO))

    def test_geraetedatei_mit_fsync_vor_dem_ersetzen(self):
        """Fund Server 18 (08.12.2026): geraet.json wird erst auf die Platte gezwungen, dann ersetzt (sonst bei Stromausfall leer)."""
        ablauf = []
        echt_fsync, echt_replace = os.fsync, os.replace
        with unittest.mock.patch("os.fsync", lambda fd: (ablauf.append("fsync"), echt_fsync(fd))), \
                unittest.mock.patch("os.replace", lambda a, b: (ablauf.append("replace"), echt_replace(a, b))):
            sicherung.geraet_aendern(self.oa, geraet_name="Test")
        self.assertEqual(ablauf[:2], ["fsync", "replace"])


class ServerAttrappe(TestZiel):
    """Ablage wie der eigene Server (NetzZiel): eigene Merkliste, die Liste nennt die SHA-256 jeder Datei, die Datei dort kann ersetzt werden."""
    art, merk, summe_vergleichen = "server", "netz:", True

    def sync_namen(self) -> list:
        """Namen der Sync-Dateien; merkt dabei ihre Summen wie NetzZiel."""
        namen = super().sync_namen()
        self.summen = {n: hashlib.sha256(self.dateien[n]).hexdigest() for n in namen}
        return namen


class OhneAenderungKeinNeuesAblegen(ZweiGeraete):
    """Fund Sync 4 (08.12.2026): Am eigenen Server legte jedes Gerät jede Runde neu ab (neuer Einmalwert, neue Bytes); die anderen lasen sie
    jedes Mal neu und legten jedes Mal eine Sicherung vor dem Synchronisieren an. Nach 5 Runden ohne Änderung waren die Schutzkopien durchrotiert."""

    def setUp(self):
        """Zwei Geräte am Server statt am Ordner, beide haben schon zweimal synchronisiert."""
        super().setUp()
        self.ziel = ServerAttrappe()
        for _ in range(2):
            self.ab(self.a, self.oa, PASSWORT)
            self.ab(self.b, self.ob, PASSWORT)

    def kopien(self, ordner):
        """Namen der Sicherungen vor dem Synchronisieren im Datenordner."""
        sicherung_ordner = os.path.join(ordner, "sicherung")
        return {n for n in os.listdir(sicherung_ordner) if n.startswith(sync.VOR_SYNC)} if os.path.isdir(sicherung_ordner) else set()

    def test_runden_ohne_aenderung(self):
        dateien, kopien = dict(self.ziel.dateien), self.kopien(self.ob)
        for _ in range(3):
            self.ab(self.a, self.oa, PASSWORT)
            self.ab(self.b, self.ob, PASSWORT)
        self.assertEqual(self.ziel.dateien, dateien)                # nichts geändert: keine Datei neu abgelegt
        self.assertEqual(self.kopien(self.ob), kopien)              # und keine Sicherung vor dem Synchronisieren

    def test_ersetzte_datei_am_server_wird_neu_abgelegt(self):
        """Liegt dort nicht mehr die zuletzt abgelegte Datei (etwa nach dem Zurückspielen einer Sicherung am Server), legt das Gerät neu ab."""
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.oa)["geraet"])
        alt = self.ziel.dateien[eigene]
        self.ziel.dateien[eigene] = alt[:-1] + bytes([alt[-1] ^ 1])
        self.ab(self.a, self.oa, PASSWORT)
        self.assertNotIn(self.ziel.dateien[eigene], (alt, alt[:-1] + bytes([alt[-1] ^ 1])))

    def test_kopie_nur_wenn_etwas_eingespielt_wird(self):
        """Die Datei des anderen Geräts ist neu, bringt aber nichts Neues (es hat nur den eigenen Stand übernommen): keine Kopie."""
        self.a.tag_setzen(MO, 100, 0, "", "")
        self.ab(self.a, self.oa, PASSWORT)
        kopien_b = self.kopien(self.ob)
        self.ab(self.b, self.ob, PASSWORT)                          # B spielt den Tag ein: eine Kopie
        self.assertEqual(len(self.kopien(self.ob) - kopien_b), 1)
        kopien_a = self.kopien(self.oa)
        self.ab(self.a, self.oa, PASSWORT)                          # A liest die neue Datei von B, darin nur der eigene Tag
        self.assertEqual(self.kopien(self.oa), kopien_a)


class Troepfeln(http.server.BaseHTTPRequestHandler):
    """Gegenstelle, die nach den Kopfzeilen nur alle 0,2 s ein Byte schickt (insgesamt über 10 s)."""
    stopp = threading.Event()

    def do_GET(self):
        """Kopfzeilen sofort, den Inhalt tröpfchenweise."""
        try:
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            for _ in range(60):
                if self.stopp.wait(0.2):
                    return
                self.wfile.write(b"x")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def log_message(self, *_):
        """Keine Ausgabe im Testlauf."""


GRENZE = sicherung.GESAMT_WARTEN * 1 + 3                     # Frist bei warten=1 plus Luft für einen vollen Testlauf


class ZeitlimitFuerDieGanzeAnfrage(unittest.TestCase):
    """Fund „NetzZiel: das Zeitlimit gilt nur je Socket-Aufruf“: Eine tröpfelnde Gegenstelle hält die Synchronisierung nicht beliebig lange fest."""

    def setUp(self):
        """Startet einen Server, der seine Antwort nur tröpfchenweise schickt."""
        Troepfeln.stopp.clear()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Troepfeln)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.adresse = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        """Beendet das Tröpfeln, hält den Server an und schließt ihn."""
        Troepfeln.stopp.set()
        self.server.shutdown()
        self.server.server_close()

    def test_netzziel(self):
        start = time.monotonic()
        with self.assertRaises(OSError):
            sicherung.NetzZiel(self.adresse, warten=1).lesen(sicherung.sync_name("a" * 16))
        self.assertLess(time.monotonic() - start, GRENZE)

    def test_github_anfrage(self):
        start = time.monotonic()
        with self.assertRaises(OSError):
            sicherung._netz_anfrage("GET", self.adresse + "/repos/x/y", {}, None, 1)
        self.assertLess(time.monotonic() - start, GRENZE)


class GeraetZuruecksetzen(unittest.TestCase):
    """Für die Werkseinstellungen: Schlüssel, Token und Merklisten verschwinden, die Gerätekennung bleibt."""

    def test_alles_auf_vorgabe_ausser_kennung(self):
        with tempfile.TemporaryDirectory() as t:
            g = sicherung.geraet_aendern(t, salz="00" * 16, schluessel="11" * 64, fremde={"22" * 16: "33" * 64}, github_repo="konto/repo",
                                         github_token="t" * 40, ablage_adresse="https://server.example", ablage_schluessel="s" * 43,
                                         freigabe=True, **{"abgleich_gelesen": {"x": "y"}, "abgleich_inhalt": "abc"})
            sicherung.geraet_zuruecksetzen(t)
            neu = sicherung.geraet_lesen(t)
            self.assertEqual(neu["geraet"], g["geraet"])
            self.assertEqual({k: v for k, v in neu.items() if k != "geraet"}, {k: v for k, v in sicherung._vorgabe().items() if k != "geraet"})

    def test_altes_merkfeld_der_geraetedatei(self):
        """Fund 17: abgleich_inhalt (bis 29.11.2026, seit dem je Ziel in abgleich_gelesen) gehört nicht mehr zur Gerätedatei.
        Eine alte Datei damit bleibt lesbar, die Werkseinstellungen lassen nur die Felder der Vorgabe übrig."""
        self.assertNotIn("abgleich_inhalt", sicherung._vorgabe())
        with tempfile.TemporaryDirectory() as t:
            pfad = os.path.join(t, sicherung.GERAET_DATEI)
            alt = {**sicherung._vorgabe(), "abgleich_inhalt": "abc"}
            with open(pfad, "w", encoding="utf-8") as f:
                json.dump(alt, f)
            self.assertEqual(sicherung.geraet_lesen(t)["geraet"], alt["geraet"])
            sicherung.geraet_zuruecksetzen(t)
            with open(pfad, encoding="utf-8") as f:
                self.assertEqual(set(json.load(f)), set(sicherung._vorgabe()))


class KoppelnNebenEigenemServer(unittest.TestCase):
    """Fund „Koppeln überschreibt eine eingerichtete Server-Adresse samt Anmeldung ohne Rückfrage“."""

    def pruefen(self, **werte):
        """koppeln_pruefen mit diesen Angaben in der Gerätedatei."""
        with tempfile.TemporaryDirectory() as t:
            sicherung.geraet_aendern(t, **werte)
            sicherung.koppeln_pruefen(t)
            return sicherung.geraet_lesen(t)

    def test_eigener_server_mit_anmeldung(self):
        with self.assertRaises(sicherung.SicherungFehler):
            self.pruefen(ablage_adresse="http://server.example:8080", ablage_schluessel="s" * 43)

    def test_eigener_server_ueber_https(self):
        with self.assertRaises(sicherung.SicherungFehler):
            self.pruefen(ablage_adresse="https://server.example")

    def test_eigener_server_ueber_http_ohne_anmeldung(self):
        for adresse in ("http://192.0.2.7:8080", "http://server.example:8793"):
            with self.subTest(adresse), self.assertRaises(sicherung.SicherungFehler):
                self.pruefen(ablage_adresse=adresse)

    def test_erneut_koppeln_und_erstes_koppeln_gehen(self):
        self.pruefen(ablage_adresse="http://192.0.2.7:8793")
        self.pruefen()


class NetzZielOhneNachweis(unittest.TestCase):
    """Sicherheitsfund S1 (14.12.2026): Eine Gegenstelle ohne Schlüssel-Ankündigung bekommt die verschlüsselte Sync-Datei nicht (sonst Orakel zum
    Offline-Raten des Sync-Passworts), und eine Ankündigung mit weniger als RUNDEN Runden nimmt das Gerät nicht an."""

    NAME = "abgleich-0123456789abcdef.zsich"

    def _ziel(self, liste: dict):
        """NetzZiel, dessen Server mit dieser Liste antwortet und jede Anfrage mit Daten festhält."""
        ziel = sicherung.NetzZiel("http://ablage.test:8793")
        gesendet = []

        def anfrage(adresse, daten=None, methode="", schluessel=""):
            """Attrappe der Serveranfrage: hält Sendungen fest, sonst kommt die Liste zurück."""
            if daten is not None:
                gesendet.append(adresse)
                return b"{}"
            return json.dumps(liste).encode()
        ziel._anfrage = anfrage
        return ziel, gesendet

    def test_ohne_ankuendigung_kein_hochladen(self):
        ziel, gesendet = self._ziel({"dateien": []})
        ziel.sync_namen()
        with self.assertRaises(sicherung.NachweisFehler) as f:
            ziel.ablegen(self.NAME, b"verschluesselt")
        self.assertEqual(gesendet, [])
        self.assertEqual(str(f.exception), sicherung.ABLAGE_OHNE_PASSWORT)

    def test_ohne_schluessel_kein_hochladen(self):
        ziel, gesendet = self._ziel({"dateien": [], "nachweis": {"salz": "01" * 16, "runden": sicherung.RUNDEN}})
        ziel.sync_namen()
        with self.assertRaises(sicherung.NachweisFehler) as f:
            ziel.ablegen(self.NAME, b"verschluesselt")
        self.assertEqual(gesendet, [])
        self.assertEqual(str(f.exception), sicherung.ABLAGE_NACHWEIS)

    def test_zu_wenige_runden_abgelehnt(self):
        schwach = {"dateien": [], "nachweis": {"salz": "01" * 16, "runden": sicherung.RUNDEN - 1}}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            db, ordner = testhilfen.geraet_anlegen(t, "a", PASSWORT, "zeiterfassung.db")
            ziel, gesendet = self._ziel(schwach)
            ableiten = unittest.mock.patch.object(sicherung, "schluessel_ableiten", wraps=sicherung.schluessel_ableiten)
            with ableiten as abgeleitet, self.assertRaises(sicherung.SicherungFehler) as f:
                sync.synchronisieren(db, ordner, ziel, PASSWORT)
        self.assertEqual(str(f.exception), sicherung.ABLAGE_ZU_SCHWACH)
        self.assertEqual((gesendet, abgeleitet.call_count), ([], 0))

    def test_zu_wenige_runden_keine_passwortpruefung(self):
        ziel, _ = self._ziel({"dateien": [], "nachweis": {"salz": "01" * 16, "runden": sicherung.RUNDEN - 1}})
        with unittest.mock.patch.object(sicherung, "schluessel_ableiten") as abgeleitet:
            self.assertFalse(sicherung.passwort_bekannt(PASSWORT, [ziel]))
        abgeleitet.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class DateienAmSpeicherort(unittest.TestCase):
    """Abnahme 16.12.2026: Die Einrichtung nennt Schritt 3 „Sync-Passwort eingeben“, wenn am Speicherort schon Sync-Dateien anderer Geräte liegen.
    Die Antwort sagt das nur als Wahrheitswert „dateien_da“ (nur wenn wahr, ohne Namen oder Pfade); mit gesetztem Sync-Passwort fragt GET nicht mehr."""

    def setUp(self):
        """Dienst der Fassung desktop mit leerem Daten- und leerem Sync-Ordner im Temp-Ordner."""
        os.environ["HO_PLATTFORM"] = "desktop"
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.daten, self.ablage = os.path.join(self.t.name, "daten"), os.path.join(self.t.name, "ablage")
        os.makedirs(self.daten), os.makedirs(self.ablage)
        self.httpd, self.db = server.erstellen(self.daten, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Dienst anhalten, Fassung und Einstellungen zurücksetzen, Temp-Ordner entfernen."""
        self.httpd.shutdown()
        self.httpd.server_close()
        os.environ.pop("HO_PLATTFORM", None)
        konfig.zuruecksetzen()
        self.t.cleanup()

    def js(self, methode, pfad, daten=None):
        """Anfrage an den Dienst: (Status, Antwort)."""
        return testhilfen.json_anfrage(self.httpd.server_address[1], methode, pfad, daten)

    def test_leerer_ordner_ohne_merkmal(self):
        s, d = self.js("PUT", "/api/abgleich", {"ordner": self.ablage})
        self.assertEqual(s, 200, d)
        self.assertNotIn("dateien_da", d)
        self.assertNotIn("dateien_da", self.js("GET", "/api/abgleich")[1])

    def test_datei_eines_anderen_geraets(self):
        fremd = "abgleich-0123456789abcdef.zsich"
        with open(os.path.join(self.ablage, fremd), "wb") as f:
            f.write(b"verschluesselt")
        s, d = self.js("PUT", "/api/abgleich", {"ordner": self.ablage})
        self.assertEqual((s, d.get("dateien_da")), (200, True), d)
        self.assertIs(self.js("GET", "/api/abgleich")[1].get("dateien_da"), True)
        for verraten in (fremd, "0123456789abcdef"):
            self.assertNotIn(verraten, json.dumps(d))
        self.assertEqual(self.js("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})[0], 200)
        self.assertNotIn("dateien_da", self.js("GET", "/api/abgleich")[1])          # danach geht es um den ersten Lauf, nicht mehr um die Überschrift

    def test_nur_eigene_datei_ohne_merkmal(self):
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.daten)["geraet"])
        with open(os.path.join(self.ablage, eigene), "wb") as f:
            f.write(b"verschluesselt")
        self.assertNotIn("dateien_da", self.js("PUT", "/api/abgleich", {"ordner": self.ablage})[1])

    def test_ziel_mit_fehler_zaehlt_wie_leer(self):
        with unittest.mock.patch.object(sicherung.OrdnerZiel, "sync_namen", side_effect=OSError("weg")):
            s, d = self.js("PUT", "/api/abgleich", {"ordner": self.ablage})
        self.assertEqual((s, "dateien_da" in d), (200, False), d)
