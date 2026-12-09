# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import os
import tempfile
import unittest
import unittest.mock
from datetime import date

from daten.db import ABSCHNITTE, KOPIEN_BEHALTEN, Db, sicherung_liste, sicherung_stand
from kern.regeln import Abschnitt


class T(unittest.TestCase):
    """Prüft die Datenbank: Tage, Jahresvorgaben, Abschnitte, Konten und Sicherung."""
    def setUp(self):
        """Legt eine Datenbank in einem neuen Unterordner eines Temp-Ordners an."""
        self.dir = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.dir, "x", "t.db"))

    def test_tag(self):
        d = date(2027, 1, 4)
        self.db.tag_setzen(d, 465, 0, "", "Test")
        t = self.db.tage(2027)[0]
        self.assertEqual((t.datum, t.ho, t.dst, t.notiz), (d, 465, 0, "Test"))
        self.db.tag_setzen(d, 0, 0, "", "")
        self.assertEqual(self.db.tage(2027), [])

    def test_jahr_vorgabe(self):
        self.assertEqual(self.db.jahr_einstellung(2030), {"anspruch": 30.0, "eigene_frei": [], "uebertrag": None})
        self.db.jahr_setzen(2030, 28, [date(2030, 5, 31)])
        self.assertEqual(self.db.jahr_einstellung(2030), {"anspruch": 28.0, "eigene_frei": [date(2030, 5, 31)], "uebertrag": None})

    def test_keine_vorlage(self):
        self.assertEqual(self.db.abschnitte(), [])                  # neue Datenbank ohne persönliche Voreinträge
        self.assertEqual(len(Db(self.db.pfad).abschnitte()), 0)

    def test_abschnitt_aendern_loeschen(self):
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 27), date(2027, 6, 26), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        a = self.db.abschnitte()[0]
        a.bis = date(2027, 7, 1)
        self.db.abschnitt_speichern(a)
        self.assertEqual(self.db.abschnitte()[0].bis, date(2027, 7, 1))
        nid = self.db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 32, "normal", "Mo,Di,Mi,Do"))
        self.assertGreater(nid, 0)
        self.db.abschnitt_loeschen(nid)
        self.assertEqual(self.db.abschnitte(2031), [])

    def test_sync_behaelt_nummern_unveraenderter_abschnitte(self):
        """Sync-Fund 2: Übernimmt das Synchronisieren die Abschnitte, behalten unveränderte ihre Nummer (offene Formulare bleiben gültig);
        nur geänderte, gelöschte und neue Abschnitte bekommen neue Zeilen."""
        bleibt = self.db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 6, 30), 30, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        weg = self.db.abschnitt_speichern(Abschnitt(date(2028, 1, 1), date(2028, 2, 29), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        satz = self.db.saetze()[ABSCHNITTE]
        neu = {"von": "2029-01-01", "bis": "2029-12-31", "wochenstunden": 20.0, "art": "teilzeit", "arbeitstage": "Mo,Di,Mi", "tagesminuten": ""}
        liste = [a for a in satz["wert"]["liste"] if a["von"] != "2028-01-01"] + [neu]
        self.db.saetze_schreiben({ABSCHNITTE: {**satz, "wert": {"liste": liste}}})
        nummern = {a.von.year: a.id for a in self.db.abschnitte()}
        self.assertEqual(nummern[2027], bleibt)
        self.assertNotIn(2028, nummern)
        self.assertNotIn(weg, nummern.values())
        self.assertEqual(self.db.abschnitte(2029)[0].wochenstunden, 20)

    def test_konten_und_sicherung(self):
        self.db.konto_setzen(2026, 5)
        self.db.tag_setzen(date(2027, 3, 1), 0, 0, "angespart", "", 2026)
        self.assertEqual([(t.art, t.konto) for t in self.db.tage_alle()], [("angespart", 2026)])
        self.assertEqual(self.db.konten()[0].tage, 5)
        datei = self.db.sicherung(os.path.join(self.dir, "sich"))
        self.assertTrue(os.path.exists(datei))


class SicherungsordnerFunde0812(unittest.TestCase):
    """Funde Server 22 und 25 (Prüfung 08.12.2026): Liste und Stand überstehen eine eben gelöschte Datei; Kopien vor Wiederherstellen und Startwerten wachsen nicht unbegrenzt."""

    def setUp(self):
        """Datenbank mit einem Tag in einem Temp-Ordner, Sicherungsordner daneben."""
        self.t = tempfile.TemporaryDirectory()
        self.db = Db(os.path.join(self.t.name, "t.db"))
        self.db.tag_setzen(date(2033, 5, 2), 480, 0, "", "")
        self.ordner = os.path.join(self.t.name, "sicherung")
        os.makedirs(self.ordner)

    def tearDown(self):
        """Entfernt den Temp-Ordner."""
        self.t.cleanup()

    def _stat_ohne(self, name):
        """os.stat, das für die Datei „name“ FileNotFoundError wirft (zwischen listdir und stat gelöscht)."""
        echt = os.stat

        def stat(pfad, *a, **k):
            """Wie os.stat, nur „name“ ist eben verschwunden."""
            if os.path.basename(pfad) == name:
                raise FileNotFoundError(pfad)
            return echt(pfad, *a, **k)
        return unittest.mock.patch("os.stat", stat)

    def test_liste_ueberspringt_eben_geloeschte_datei(self):
        """Fund 22: Eine zwischen listdir und stat gelöschte Datei fehlt in der Liste, statt sie scheitern zu lassen."""
        for n in ("a.db", "b.db"):
            open(os.path.join(self.ordner, n), "wb").close()
        with self._stat_ohne("b.db"):
            liste = sicherung_liste(self.ordner)
        self.assertEqual([x["name"] for x in liste], ["a.db"])

    def test_stand_ueberspringt_eben_geloeschte_juengste(self):
        """Fund 22: Verschwindet die jüngste Sicherung, gilt die nächstjüngere als Stand."""
        for n in ("zeiterfassung-2033-05-01.db", "zeiterfassung-2033-05-02.db"):
            open(os.path.join(self.ordner, n), "wb").close()
        with self._stat_ohne("zeiterfassung-2033-05-02.db"):
            stand = sicherung_stand(self.ordner)
        self.assertEqual(stand["datei"], "zeiterfassung-2033-05-01.db")

    def _namen(self, vorsilbe):
        """Dateien im Sicherungsordner mit dieser Vorsilbe."""
        return [n for n in os.listdir(self.ordner) if n.startswith(vorsilbe)]

    def test_kopien_vor_startwerten_hoechstens_fuenf(self):
        """Fund 25: Von den Kopien vor Startwerten bleiben die letzten KOPIEN_BEHALTEN, die neue immer."""
        for _ in range(KOPIEN_BEHALTEN + 3):
            neu = self.db._kopie("vor-startwerte")
        self.assertEqual(len(self._namen("vor-startwerte-")), KOPIEN_BEHALTEN)
        self.assertTrue(os.path.exists(neu))

    def test_kopien_vor_wiederherstellung_hoechstens_fuenf(self):
        """Fund 25: Von den Kopien vor dem Wiederherstellen bleiben die letzten KOPIEN_BEHALTEN, die neue immer."""
        quelle = os.path.join(self.t.name, "quelle.db")
        self.db._kopieren(self.db.pfad, quelle)
        for _ in range(KOPIEN_BEHALTEN + 3):
            davor = self.db.wiederherstellen(quelle, self.ordner)["davor"]
        self.assertEqual(len(self._namen("vor-wiederherstellung-")), KOPIEN_BEHALTEN)
        self.assertIn(davor, self._namen("vor-wiederherstellung-"))

    def test_aufraeumen_behaelt_die_neue_auch_bei_uhr_in_der_zukunft(self):
        """Fund 25: Ältere Kopien mit Zeit in der Zukunft verdrängen die neue nicht."""
        for n in range(KOPIEN_BEHALTEN):
            pfad = os.path.join(self.ordner, f"vor-startwerte-2099-01-0{n + 1}_000000.db")
            open(pfad, "wb").close()
            os.utime(pfad, (4102444800 + n, 4102444800 + n))       # Jahr 2100: jünger als die neue Kopie
        neu = self.db._kopie("vor-startwerte")
        self.assertTrue(os.path.exists(neu))
        self.assertEqual(len(self._namen("vor-startwerte-")), KOPIEN_BEHALTEN)

    def test_nicht_loeschbare_alte_kopie_haelt_wiederherstellen_nicht_auf(self):
        """Eine alte Kopie, die sich nicht löschen lässt (unter Windows gerade offen), lässt das schon gelungene Einspielen nicht scheitern."""
        quelle = os.path.join(self.t.name, "quelle.db")
        self.db._kopieren(self.db.pfad, quelle)
        for _ in range(KOPIEN_BEHALTEN):
            self.db.wiederherstellen(quelle, self.ordner)

        def gesperrt(pfad):
            """Wie eine Datei, die ein anderes Programm offen hält."""
            raise PermissionError(13, "gesperrt", pfad)
        with unittest.mock.patch("os.remove", gesperrt):
            davor = self.db.wiederherstellen(quelle, self.ordner)["davor"]
        self.assertIn(davor, self._namen("vor-wiederherstellung-"))

    def test_eben_verschwundene_alte_kopie_haelt_wiederherstellen_nicht_auf(self):
        """Nachbesserung Fund 25: Verschwindet eine alte Kopie beim Aufräumen (gleichzeitig gelöscht), gilt das schon gelungene Einspielen trotzdem."""
        quelle = os.path.join(self.t.name, "quelle.db")
        self.db._kopieren(self.db.pfad, quelle)
        for _ in range(KOPIEN_BEHALTEN):
            self.db.wiederherstellen(quelle, self.ordner)
        echt = os.path.getmtime

        def weg(pfad):
            """Wie os.path.getmtime, nur die älteste Kopie ist eben verschwunden."""
            if os.path.basename(pfad) == sorted(self._namen("vor-wiederherstellung-"))[0]:
                raise FileNotFoundError(pfad)
            return echt(pfad)
        with unittest.mock.patch("os.path.getmtime", weg):
            davor = self.db.wiederherstellen(quelle, self.ordner)["davor"]
        self.assertIn(davor, self._namen("vor-wiederherstellung-"))


if __name__ == "__main__":
    unittest.main()
