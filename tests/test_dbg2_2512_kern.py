# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehlersuche 25.12.2026, Durchgang 2, Rechenkern und Datenhaltung: Papierkorb mit gekappter Dienstbefreiung, Jahreslimit vor „Erfassung gültig ab“,
Abschnitte mit gleichem Beginn auf zwei Geräten, Sammel-Import über gestempelte Tage, Schreibfehler bei Profilwahl und Urlaub, Transaktion Db.aufnahme.
Erwartungen von Hand gerechnet; nur Wegwerf-Datenbanken mit erfundenen Tagen."""
import sqlite3
import threading
import unittest
from datetime import date, datetime
from unittest import mock

from daten import konfig, papierkorb, stempel
from daten.db_schema import RESTURLAUB_BEHALTEN
from kern import bericht, regeln
from kern.regeln import Abschnitt
from routen import routen_urlaub as ru
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from tests.vorlage import frisch, standard_db

TAG = date(2027, 3, 2)                                   # Dienstag ohne Feiertag
VOLL = sqlite3.OperationalError("database or disk is full")
STARTWERTE = {"ab": "2027-06-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 20, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}


def speichern(db, d: date, **felder) -> dict:
    """Speichert den Tag d wie PUT /api/tag."""
    return rz.tag_mit_rueckgaengig(db, {"datum": d.isoformat(), "art": "", **felder})


def tag_am(db, d: date):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


class Grundlage(unittest.TestCase):
    """Regeln ab Werk vor und nach jedem Test."""

    def setUp(self):
        """Setzt die Regeln zurück und öffnet eine leere Datenbank."""
        self.db = standard_db(self)


class PapierkorbHoltZurueck(Grundlage):
    """Was sich speichern ließ, kommt nach dem Löschen ganz zurück: gekappte Dienstbefreiung, 24 Stunden."""

    def test_gekappte_dienstbefreiung_kommt_zurueck(self):
        """4:00 HO und 2:00 befreit, dann 8:00 HO (Speichern erlaubt den Bestand), Tag leeren, wiederherstellen: 480 und 120 stehen wieder da."""
        speichern(self.db, TAG, ho="4:00", befreit="2:00")
        speichern(self.db, TAG, ho="8:00", befreit="2:00")
        speichern(self.db, TAG)
        self.assertIsNone(tag_am(self.db, TAG))
        rz.aus_papierkorb(self.db, papierkorb.liste(self.db)[0]["id"])
        t = tag_am(self.db, TAG)
        self.assertEqual((t.ho, t.befreit), (480, 120))

    def test_tag_mit_24_stunden_kommt_zurueck(self):
        """00:00–24:00 mit Freigabe (über Mitternacht erlaubt, ohne Regelarbeitszeit): geleert und wiederhergestellt stehen wieder 1440 Minuten da."""
        konfig.setzen({"regelzeit_an": False, "stempel_mitternacht": True})
        speichern(self.db, TAG, freigabe=True, eintraege=[{"art": "ho", "kommen": "00:00", "gehen": "24:00", "pause": "0:00"}])
        speichern(self.db, TAG)
        rz.aus_papierkorb(self.db, papierkorb.liste(self.db)[0]["id"])
        self.assertEqual(tag_am(self.db, TAG).ho, 1440)

    def test_grenzen_beim_speichern_bleiben(self):
        """Neu eingetragen bleibt zu viel Dienstbefreiung abgelehnt (8:00 Soll, 8:00 HO, 2:00 befreit)."""
        with self.assertRaises(Fehler):
            speichern(self.db, TAG, ho="8:00", befreit="2:00")


class LimitVorErfassung(Grundlage):
    """Tage vor „Erfassung gültig ab“ zählen nicht zum Jahreslimit, also sperrt das Limit sie auch nicht."""

    def test_notiz_an_altem_gleittag(self):
        """20 Gleittage als Startwert ab 01.06.: die Anmerkung am Gleittag vom 02.03. lässt sich speichern, der Zähler bleibt 20."""
        self.db.tag_setzen(TAG, 0, 0, "gleittag", "")
        self.db.startwerte_setzen(STARTWERTE, sichern=False)
        speichern(self.db, TAG, art="gleittag", notiz="alt")
        self.assertEqual(tag_am(self.db, TAG).notiz, "alt")

    def test_ab_dem_beginn_gilt_das_limit(self):
        """Am 01.06. selbst (Dienstag, zählt) ist der 21. Gleittag abgelehnt."""
        self.db.startwerte_setzen(STARTWERTE, sichern=False)
        with self.assertRaises(Fehler):
            speichern(self.db, date(2027, 6, 1), art="gleittag")


class AbschnitteGleicherBeginn(Grundlage):
    """Zwei Abschnitte mit demselben Beginn: Das Soll hängt nicht an der Reihenfolge der Eingabe (nach dem Synchronisieren andere Nummern)."""

    def test_soll_unabhaengig_von_der_eingabe(self):
        """40 h ganzes Jahr und 20 h erstes Halbjahr, beide ab 01.01.: am 02.03. gilt auf beiden Geräten der kürzere mit 4:00."""
        ganz = Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 40.0, "normal", "Mo,Di,Mi,Do,Fr")
        halb = Abschnitt(date(2027, 1, 1), date(2027, 6, 30), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr")
        for reihenfolge in ((ganz, halb), (halb, ganz)):
            db = frisch()
            for a in reihenfolge:
                db.abschnitt_speichern(a)
            for liste in (db.abschnitte(), db.abschnitte(2027)):
                with self.subTest(erster=reihenfolge[0].wochenstunden):
                    self.assertEqual(regeln.tagessoll_min(TAG, liste), 240)


class ImportUeberGestempelt(Grundlage):
    """Sammel-Import ohne Uhrzeit ersetzt einen Tag mit Uhrzeiten."""

    JETZT = datetime(2027, 3, 10, 12, 0)

    def _importieren(self, **felder):
        """Importiert den Tag TAG mit 3:00 HO."""
        rz.tage_import(self.db, {"tage": [{"datum": TAG.isoformat(), "art": "", "ho": "3:00", **felder}]}, self.JETZT)

    def test_alte_uhrzeiten_sind_weg(self):
        """8:00–11:00 HO als Eintrag, Import 3:00 HO ohne Uhrzeit: der Tag zeigt keine alten Uhrzeiten mehr."""
        speichern(self.db, TAG, eintraege=[{"art": "ho", "kommen": "08:00", "gehen": "11:00", "pause": ""}])
        self.assertEqual(len(stempel.eintraege(self.db, tag_am(self.db, TAG))), 1)
        self._importieren()
        self.assertEqual(stempel.eintraege(self.db, tag_am(self.db, TAG)), [])

    def test_gleiche_uhrzeit_behaelt_die_eintraege(self):
        """Import mit denselben Uhrzeiten lässt die gemerkten Einträge stehen."""
        speichern(self.db, TAG, eintraege=[{"art": "ho", "kommen": "08:00", "gehen": "11:00", "pause": ""}])
        self._importieren(kommen="08:00", gehen="11:00", ort="ho")
        self.assertEqual(stempel.eintraege(self.db, tag_am(self.db, TAG)), [["ho", 480, 660, 0, 180]])

    def test_tag_ohne_eigene_uhrzeit_behaelt_die_eintraege(self):
        """HO 8:00–11:00 und 1:00 Büro ohne Uhrzeit: Die Tageszeile trägt keine Uhrzeit, ein Import mit denselben Minuten lässt die Liste stehen,
        einer mit anderen Minuten nicht."""
        speichern(self.db, TAG, eintraege=[{"art": "ho", "kommen": "08:00", "gehen": "11:00", "pause": ""}, {"art": "dst", "dauer": "1:00"}])
        vorher = stempel.eintraege(self.db, tag_am(self.db, TAG))
        self.assertLess(tag_am(self.db, TAG).kommen, 0)
        self.assertIn(["ho", 480, 660, 0, 180], vorher)
        self._importieren(dst="1:00")
        self.assertEqual(stempel.eintraege(self.db, tag_am(self.db, TAG)), vorher)
        self._importieren(dst="2:00")
        self.assertEqual(stempel.eintraege(self.db, tag_am(self.db, TAG)), [])

    def test_import_neben_laufender_uhr(self):
        """Uhr läuft seit 09:00: ein Import 08:00–11:00 desselben Tages wird abgelehnt, nichts gespeichert; ohne Uhrzeit geht er."""
        jetzt = datetime(2027, 3, 2, 10, 0)
        self.db.stempel_setzen("ho", datetime(2027, 3, 2, 9, 0))
        zeile = {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "11:00", "ort": "ho"}
        with self.assertRaises(Fehler):
            rz.tage_import(self.db, {"tage": [zeile]}, jetzt)
        self.assertIsNone(tag_am(self.db, TAG))


class Schreibfehler(Grundlage):
    """Voller Speicher mitten in einer Aktion: Es gilt der alte Stand, im Speicher wie in der Datei."""

    def test_profilwahl(self):
        """Scheitert das Speichern der Regeln, rechnet die App weiter mit den gespeicherten."""
        self.db.tag_setzen(TAG, 60, 0, "", "")
        vorher = dict(konfig.CFG)
        name = next(n for n, p in konfig.PROFILE_FEST.items() if any(vorher.get(k) != w for k, w in p["werte"].items()))
        with mock.patch.object(konfig, "speichern", side_effect=VOLL), self.assertRaises(sqlite3.OperationalError):
            konfig.profil_waehlen(self.db, name)
        self.assertEqual(konfig.CFG, vorher)
        konfig.profil_waehlen(self.db, name)
        self.assertNotEqual(konfig.CFG, vorher)
        self.assertEqual(konfig.gewaehlt(self.db), name)

    def test_urlaub(self):
        """Scheitert das Konto, bleiben auch Anspruch, „Resturlaub behalten“ und Übertrag, wie sie waren."""
        angaben = {"jahr": 2027, "anspruch": 25, "resturlaub_behalten": True, "uebertrag": 3, "konten": [{"herkunft": 2026, "tage": 5}]}
        vorher = self.db.jahr_einstellung(2027)
        with mock.patch.object(self.db, "konto_setzen", side_effect=VOLL), self.assertRaises(sqlite3.OperationalError):
            ru.urlaub_speichern(self.db, angaben)
        self.assertEqual(self.db.jahr_einstellung(2027), vorher)
        self.assertIsNone(self.db.meta_lesen(RESTURLAUB_BEHALTEN.format(2027), None))
        ru.urlaub_speichern(self.db, angaben)
        self.assertEqual((self.db.jahr_einstellung(2027)["anspruch"], self.db.jahr_einstellung(2027)["uebertrag"]), (25, 3))


class Aufnahme(Grundlage):
    """Gegentests zur Transaktion Db.aufnahme (Durchgang 1)."""

    def test_abgefangener_fehler_und_weiterschreiben(self):
        """Ein in der Aufnahme abgefangener Fehler verwirft nichts: Tage davor und danach stehen in der Datei und in der Aufnahme."""
        folgetag = date(2027, 3, 3)
        with self.db.aufnahme() as auf:
            self.db.tag_setzen(TAG, 60, 0, "", "")
            with self.assertRaises(ValueError):
                self.db.abschnitt_speichern(Abschnitt(TAG, TAG, 40.0, "normal", "Mo,Mo"))
            self.db.tag_setzen(folgetag, 120, 0, "", "")
        self.assertEqual(sorted(auf), [TAG.isoformat(), folgetag.isoformat()])
        self.assertEqual([t.ho for t in self.db.tage(2027)], [60, 120])

    def test_leser_im_anderen_faden_sieht_nie_zurueckgerolltes(self):
        """Ein Leser wartet auf das Ende der Aufnahme und sieht nach dem Rollback den alten Stand, auch nicht aus dem Zwischenspeicher."""
        self.db.tag_setzen(TAG, 60, 0, "", "")
        gelesen, start = [], threading.Event()

        def lesen():
            """Liest den Tag, während die Aufnahme läuft."""
            start.set()
            gelesen.append(tag_am(self.db, TAG).ho)

        faden = threading.Thread(target=lesen)
        with self.assertRaises(RuntimeError), self.db.aufnahme():
            self.db.tag_setzen(TAG, 300, 0, "", "")
            self.assertEqual(tag_am(self.db, TAG).ho, 300)
            faden.start()
            start.wait(5)
            raise RuntimeError("Abbruch")
        faden.join(10)
        self.assertEqual((gelesen, tag_am(self.db, TAG).ho), ([60], 60))

    def test_sicherung_waehrend_der_aufnahme(self):
        """Eine Sicherung aus einem anderen Faden wartet auf das Ende der Aufnahme und enthält beide Tage, nie nur den ersten."""
        gesichert, start = [], threading.Event()

        def sichern():
            """Sichert, während die Aufnahme läuft."""
            start.set()
            gesichert.append(self.db.sicherung_bytes())

        faden = threading.Thread(target=sichern)
        with self.db.aufnahme():
            self.db.tag_setzen(TAG, 60, 0, "", "")
            faden.start()
            start.wait(5)
            self.db.tag_setzen(date(2027, 3, 3), 120, 0, "", "")
        faden.join(10)
        kopie = sqlite3.connect(":memory:")
        self.addCleanup(kopie.close)
        kopie.deserialize(gesichert[0])
        self.assertEqual(kopie.execute("SELECT COUNT(*) FROM tag").fetchone()[0], 2)


class PrognoseLetzterArbeitstag(Grundlage):
    """Prognose am letzten Arbeitstag des Monats: kein Resttag nach heute, die Zahlen bleiben endlich."""

    def test_letzter_arbeitstag(self):
        """Mo–Mi 29.–31.03.2027: Am Mi 31.03. mit gebuchten 8:00 bleibt kein geplanter Resttag."""
        self.db.tag_setzen(date(2027, 3, 31), 480, 0, "", "")
        p = bericht.hochrechnung(self.db.tage(2027), set(), [], date(2027, 3, 1), date(2027, 3, 31), None, date(2027, 3, 31))
        self.assertTrue(p is None or p["rest_tage"] == 0, p)

    def _woche(self, art: str, befreit: int) -> tuple:
        """Mo–Mi 28.–30.06.2027, heute Mo, Mi mit art oder Dienstbefreiung; 2,5 Büro-Tage je Woche (die Hälfte der Tage): (Rest-Tage, geplant, Büro)."""
        self.db.tag_setzen(date(2027, 6, 30), 0, 0, art, "", befreit=befreit)
        p = bericht.hochrechnung(self.db.tage(2027), set(), [], date(2027, 6, 1), date(2027, 6, 30), 2.5, date(2027, 6, 28))
        return p["rest_tage"], p["geplant"], p["buero"]

    def test_stundenweise_befreiter_resttag(self):
        """4:00 befreit am Mi: geplant 8:00 + 8:00 + 4:00 = 20:00, die Hälfte Büro sind 10:00 (nicht 12:00)."""
        self.assertEqual(self._woche("", 240), (3, "20:00", "10:00"))

    def test_ganz_befreiter_tag_wie_urlaub(self):
        """8:00 befreit am Mi: zwei Rest-Tage mit 16:00, davon 8:00 Büro, genau wie mit Urlaub."""
        self.assertEqual(self._woche("", 480), (2, "16:00", "08:00"))
        self.assertEqual(self._woche("urlaub", 0), (2, "16:00", "08:00"))


if __name__ == "__main__":
    unittest.main()
