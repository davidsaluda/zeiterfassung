# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""„Daten prüfen“: Befunde ignorieren (Auftrag 01.12.2026). Ein ignorierter Befund verschwindet aus der Liste, steht unter „ignoriert“,
wandert mit Synchronisieren und Sicherung mit und erscheint wieder, sobald sich seine Zahl ändert. Alle Tage sind erfunden."""
import os
import sys
import tempfile
import unittest
from unittest import mock
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from kern import eintraege_pruefen as ep
from daten import konfig, sync
from daten.db import Db, PRUEFEN_IGNORIERT_VORSILBE as VORSILBE


class Grundlage(unittest.TestCase):
    """Wegwerf-Datenbank mit Anspruch 2 Tage 2026 und 3 Urlaubstagen: ein Befund „1 Urlaubstag mehr“."""

    def setUp(self):
        """Setzt die Einstellungen zurück und legt eine Datenbank mit drei Urlaubstagen im Februar 2026 an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.db = self.neue_db("a.db")
        self.db.jahr_setzen(2026, 2, [])
        for tag in (2, 3, 4):
            self.urlaub(self.db, tag)

    def neue_db(self, name: str) -> Db:
        """Eine leere Datenbank im Temp-Ordner; die Gerätekennung kommt aus dem Namen (der Sync braucht je Gerät eine eigene)."""
        return Db(os.path.join(self.ordner.name, name), name[0] * 16)

    @staticmethod
    def urlaub(db, tag: int) -> None:
        """Ein Urlaubstag im März 2026."""
        db.tag_setzen(date(2026, 3, tag), 0, 0, "urlaub", "", 0, "", 0, -1, -1, 0)

    def schluessel(self, db=None) -> str:
        """Schlüssel des einzigen sichtbaren Befunds."""
        [f] = ep.pruefen(db or self.db)["funde"]
        return f["schluessel"]


class Ignorieren(Grundlage):
    """Ignorieren, wieder anzeigen, neuer Wert."""

    def test_befund_hat_festen_schluessel(self):
        """Der Schlüssel hat eine feste Form und hängt nicht vom letzten Urlaubstag ab, nur von Art, Jahr und Zahl."""
        s = self.schluessel()
        self.assertRegex(s, r"\A[0-9a-f]{16}\Z")
        self.db.tag_setzen(date(2026, 3, 4), 0, 0, "", "", 0, "", 0, -1, -1, 0)
        self.urlaub(self.db, 9)                                    # gleiche Zahl, späterer Tag
        self.assertEqual(self.schluessel(), s)

    def test_ignoriert_verschwindet_und_steht_unter_ignoriert(self):
        s = self.schluessel()
        r = ep.ignorieren(self.db, s, True)
        self.assertEqual(r["funde"], [])
        self.assertEqual([f["schluessel"] for f in r["ignoriert"]], [s])
        self.assertEqual(ep.pruefen(self.db)["ignoriert"][0]["text"], "2026: 1 Urlaubstag mehr eingetragen als Anspruch und Übertrag.")

    def test_wieder_anzeigen(self):
        s = self.schluessel()
        ep.ignorieren(self.db, s, True)
        r = ep.ignorieren(self.db, s, False)
        self.assertEqual([f["schluessel"] for f in r["funde"]], [s])
        self.assertEqual(r["ignoriert"], [])

    def test_neue_zahl_macht_ihn_wieder_sichtbar(self):
        ep.ignorieren(self.db, self.schluessel(), True)
        self.urlaub(self.db, 5)                                    # jetzt 2 Tage mehr
        r = ep.pruefen(self.db)
        self.assertEqual([f["text"] for f in r["funde"]], ["2026: 2 Urlaubstage mehr eingetragen als Anspruch und Übertrag."])
        self.assertEqual(r["ignoriert"], [])

    def test_jahr_und_konto_getrennt(self):
        """Gleiche Art (urlaub-ueber-anspruch) für Jahr und angespartes Konto: zwei verschiedene Schlüssel."""
        self.db.konto_setzen(2024, 1)
        for tag in (10, 11):
            self.db.tag_setzen(date(2026, 3, tag), 0, 0, "angespart", "", 2024, "", 0, -1, -1, 0)
        funde = ep.pruefen(self.db)["funde"]
        self.assertEqual(len(funde), 2)
        self.assertEqual(len({f["schluessel"] for f in funde}), 2)

    def test_rechnet_die_funde_nur_einmal(self):
        """Ein Klick auf Ignorieren rechnet die Funde einmal, nicht zweimal (bei vielen Jahren über 150 ms je Lauf)."""
        s = self.schluessel()
        with mock.patch.object(ep, "funde", wraps=ep.funde) as gezaehlt:
            ep.ignorieren(self.db, s, True)
            ep.ignorieren(self.db, s, False)
        self.assertEqual(gezaehlt.call_count, 2)

    def test_nur_schluessel_eines_heutigen_befunds(self):
        """Ignorieren nimmt nur Schlüssel heutiger Befunde an (sonst wüchse die Liste der Einstellungen ohne Grenze)."""
        for falsch in ("0" * 16, "abc", "", None, 5, ["x"], "G" * 16, self.schluessel() + "0"):
            with self.subTest(falsch=falsch), self.assertRaises(konfig.KonfigFehler):
                ep.ignorieren(self.db, falsch, True)
        with self.assertRaises(konfig.KonfigFehler):
            ep.ignorieren(self.db, self.schluessel(), "ja")
        self.assertEqual(self.db.meta_mit(VORSILBE), {})

    def test_alle_ignoriert_mehr_zaehlt_nur_sichtbare(self):
        ep.ignorieren(self.db, self.schluessel(), True)
        r = ep.pruefen(self.db)
        self.assertEqual((r["funde"], r["mehr"], len(r["ignoriert"])), ([], 0, 1))

    def test_leere_datenbank(self):
        r = ep.pruefen(self.neue_db("leer.db"))
        self.assertEqual((r["funde"], r["ignoriert"], r["mehr"]), ([], [], 0))


class SyncUndSicherung(Grundlage):
    """Die Einstellung wandert mit Synchronisieren und Sicherung; alte Sicherungen ohne sie bleiben lesbar."""

    def test_sync_uebernimmt_ignorieren_und_zuruecknehmen(self):
        b = self.neue_db("b.db")
        b.jahr_setzen(2026, 2, [])
        for tag in (2, 3, 4):
            self.urlaub(b, tag)
        s = self.schluessel()
        ep.ignorieren(self.db, s, True)
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(self.db)))
        self.assertEqual(ep.pruefen(b)["funde"], [])
        ep.ignorieren(self.db, s, False)
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(self.db)))
        self.assertEqual([f["schluessel"] for f in ep.pruefen(b)["funde"]], [s])

    def test_sync_lehnt_anderen_wert_ab(self):
        """Nur der Wert "1" gilt; eine Datei mit anderem Wert ist ungültig (dieselbe Regel wie beim Wiederherstellen)."""
        satz = {"art": "meta", "schluessel": VORSILBE + "0" * 16, "wert": {"v": "2"}, "zeit": "", "geraet": "", "fassung": {"a" * 16: 1}}
        with self.assertRaises(ValueError):
            sync.satz_pruefen(satz)
        sync.satz_pruefen({**satz, "wert": {"v": "1"}})

    def test_format_ab_10(self):
        """Ältere Geräte (Format 9) lehnten den neuen Schlüssel ab; ab 10 melden sie „bitte aktualisieren“."""
        self.assertGreaterEqual(sync.FORMAT, 10)

    def test_sicherung_uebernimmt_einstellung(self):
        s = self.schluessel()
        ep.ignorieren(self.db, s, True)
        datei = os.path.join(self.ordner.name, "sicherung.db")
        with open(datei, "wb") as f:
            f.write(self.db.sicherung_bytes())
        b = self.neue_db("b.db")
        b.wiederherstellen(datei, os.path.join(self.ordner.name, "sich"))
        r = ep.pruefen(b)
        self.assertEqual((r["funde"], [f["schluessel"] for f in r["ignoriert"]]), ([], [s]))

    def test_alte_sicherung_ohne_einstellung_lesbar(self):
        datei = os.path.join(self.ordner.name, "alt.db")
        with open(datei, "wb") as f:
            f.write(self.db.sicherung_bytes())
        b = self.neue_db("b.db")
        b.wiederherstellen(datei, os.path.join(self.ordner.name, "sich"))
        self.assertEqual(len(ep.pruefen(b)["funde"]), 1)

    def test_sicherung_mit_falschem_wert_abgelehnt(self):
        """Ein Merker mit anderem Wert als "1" macht die Sicherung ungültig (wie die Jahreswechsel-Merker)."""
        self.db.meta_setzen(VORSILBE + "0" * 16, "x")
        datei = os.path.join(self.ordner.name, "kaputt.db")
        with open(datei, "wb") as f:
            f.write(self.db.sicherung_bytes())
        b = self.neue_db("b.db")
        with self.assertRaises(Exception):
            b.wiederherstellen(datei, os.path.join(self.ordner.name, "sich"))
        self.assertEqual(b.tage_alle(), [])


if __name__ == "__main__":
    unittest.main()
