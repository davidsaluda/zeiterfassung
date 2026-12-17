# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Android: Die Wahl des Cloud-Ordners (handy_start.ziel_setzen, ohne PUT) schaltet „Automatisch synchronisieren“ ein wie ordner_einrichten am Desktop;
bewusst ausgeschaltet bleibt aus, ein Neustart oder eine zweite Wahl ändert nichts (Fehler 16.12.2026)."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT  # noqa: E402

sys.path.insert(0, os.path.join(HAUPT, "python"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import desktop  # noqa: E402
import handy_start  # noqa: E402
from daten import sicherung  # noqa: E402
from routen import ziele  # noqa: E402

JAVA = os.path.join(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java")

UEBERGABE = "/data/user/0/de.zeiterfassung.app/files/wolke"     # immer derselbe Übergabe-Ordner, gleich welcher Cloud-Ordner gewählt ist


class OrdnerwahlAndroid(unittest.TestCase):
    """ziel_setzen nach der Ordnerwahl: dieselbe Regel wie ordner_einrichten, ohne ziel_ordner in geraet.json."""

    def setUp(self):
        """Wegwerf-Datenordner, Dienst gilt als gestartet ohne Ordner."""
        self.ordner = tempfile.TemporaryDirectory()
        self.daten = self.ordner.name
        self.flicken = mock.patch.dict(handy_start._zustand, {"daten": self.daten, "wolke": "", "art": ""}, clear=True)
        self.flicken.start()

    def tearDown(self):
        """Flicken zurück, Ordner weg."""
        self.flicken.stop()
        self.ordner.cleanup()

    def _geraet(self) -> dict:
        """Gerätedatei jetzt."""
        return sicherung.geraet_lesen(self.daten)

    def test_erste_wahl_schaltet_automatik_ein(self):
        handy_start.ziel_setzen(UEBERGABE, "drive")
        self.assertTrue(self._geraet()["abgleich_auto"])
        self.assertEqual(self._geraet()["ziel_ordner"], "")      # Android: das Ziel ist die Hülle, kein Ordner-Rückfall in ziel_aus_umgebung

    def test_bewusst_aus_bleibt_aus(self):
        sicherung.geraet_aendern(self.daten, abgleich_auto=False, sync_auto_gewaehlt=True)
        handy_start.ziel_setzen(UEBERGABE, "drive")
        self.assertFalse(self._geraet()["abgleich_auto"])

    def test_zweite_wahl_aendert_nichts(self):
        handy_start.ziel_setzen(UEBERGABE, "drive")
        sicherung.geraet_aendern(self.daten, abgleich_auto=False)
        handy_start.ziel_setzen(UEBERGABE, "lokal")
        self.assertFalse(self._geraet()["abgleich_auto"])

    def test_neustart_mit_gewaehltem_ordner_aendert_nichts(self):
        """starten hat den Ordner schon übernommen; der Aufruf danach (MainActivity) ist keine neue Wahl."""
        handy_start._zustand.update(wolke=UEBERGABE, art="drive")
        handy_start.ziel_setzen(UEBERGABE, "drive")
        self.assertFalse(self._geraet()["abgleich_auto"])

    def test_entfernen_laesst_automatik_neu_waehlen_schaltet_ein(self):
        handy_start.ziel_setzen(UEBERGABE, "drive")
        handy_start.ziel_setzen("", "")
        self.assertTrue(self._geraet()["abgleich_auto"])
        sicherung.geraet_aendern(self.daten, abgleich_auto=False)
        handy_start.ziel_setzen(UEBERGABE, "drive")
        self.assertTrue(self._geraet()["abgleich_auto"])

    def test_vor_dem_start_ohne_datei(self):
        handy_start._zustand.pop("daten")
        handy_start.ziel_setzen(UEBERGABE, "drive")
        self.assertEqual(handy_start._zustand["wolke"], UEBERGABE)
        self.assertFalse(os.path.exists(os.path.join(self.daten, sicherung.GERAET_DATEI)))

    def test_erstwahl_nach_prozess_ende_schaltet_ein(self):
        """Prozess während der Ordnerauswahl beendet: starten bekam den Ordner schon, die Hülle meldet die Wahl aber als erste."""
        handy_start._zustand.update(wolke=UEBERGABE, art="drive")
        handy_start.ziel_setzen(UEBERGABE, "drive", True)
        self.assertTrue(self._geraet()["abgleich_auto"])

    def test_erstwahl_bewusst_aus_bleibt_aus(self):
        sicherung.geraet_aendern(self.daten, abgleich_auto=False, sync_auto_gewaehlt=True)
        handy_start._zustand.update(wolke=UEBERGABE, art="drive")
        handy_start.ziel_setzen(UEBERGABE, "drive", True)
        self.assertFalse(self._geraet()["abgleich_auto"])


class BestandEinmal(unittest.TestCase):
    """Geräte mit Ordner aus der Zeit vor der Regel: Beim ersten Start schaltet die Automatik einmal ein, danach nie wieder."""

    def setUp(self):
        """Wegwerf-Datenordner."""
        self.ordner = tempfile.TemporaryDirectory()
        self.daten = self.ordner.name

    def tearDown(self):
        """Ordner weg."""
        self.ordner.cleanup()

    def _geraet(self) -> dict:
        """Gerätedatei jetzt."""
        return sicherung.geraet_lesen(self.daten)

    def test_ordner_da_schaltet_einmal_ein(self):
        ziele.ordner_bestand_umstellen(self.daten, UEBERGABE)
        self.assertTrue(self._geraet()["abgleich_auto"])
        self.assertTrue(self._geraet()[ziele.ORDNER_BESTAND_MERKER])
        sicherung.geraet_aendern(self.daten, abgleich_auto=False)
        ziele.ordner_bestand_umstellen(self.daten, UEBERGABE)
        self.assertFalse(self._geraet()["abgleich_auto"])

    def test_alte_geraetedatei_ohne_merker(self):
        """geraet.json aus einer älteren Version kennt den Merker nicht: gilt als Bestand."""
        import json
        sicherung.geraet_aendern(self.daten, ziel_ordner=self.daten)
        pfad = os.path.join(self.daten, sicherung.GERAET_DATEI)
        with open(pfad, encoding="utf-8") as f:
            alt = json.load(f)
        del alt[ziele.ORDNER_BESTAND_MERKER]
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(alt, f)
        ziele.ordner_bestand_umstellen(self.daten)
        self.assertTrue(self._geraet()["abgleich_auto"])
        self.assertTrue(self._geraet()[ziele.ORDNER_BESTAND_MERKER])

    def test_bewusst_aus_bleibt_aus(self):
        sicherung.geraet_aendern(self.daten, sync_auto_gewaehlt=True)
        ziele.ordner_bestand_umstellen(self.daten, UEBERGABE)
        self.assertFalse(self._geraet()["abgleich_auto"])
        self.assertTrue(self._geraet()[ziele.ORDNER_BESTAND_MERKER])

    def test_ohne_ordner_merker_gesetzt_spaeter_nichts(self):
        """Ein neues Gerät gilt nach dem ersten Start nie als Bestand."""
        ziele.ordner_bestand_umstellen(self.daten, "")
        self.assertFalse(self._geraet()["abgleich_auto"])
        self.assertTrue(self._geraet()[ziele.ORDNER_BESTAND_MERKER])
        ziele.ordner_bestand_umstellen(self.daten, UEBERGABE)
        self.assertFalse(self._geraet()["abgleich_auto"])

    def test_lesefehler_haelt_den_start_nicht_auf(self):
        with mock.patch.object(sicherung, "geraet_lesen", side_effect=OSError("gesperrt")):
            ziele.ordner_bestand_umstellen(self.daten, UEBERGABE)

    def test_desktop_start_mit_ordner(self):
        import types
        sicherung.geraet_aendern(self.daten, ziel_ordner=self.daten)
        dienst = types.SimpleNamespace(server_address=("127.0.0.1", 8796))
        desktop._dienst_erstellen(types.SimpleNamespace(erstellen=lambda *a: (dienst, "db")), self.daten, "geheim")
        self.assertTrue(self._geraet()["abgleich_auto"])

    def test_android_start_mit_ordner(self):
        """starten bekommt den Ordner von der Hülle; geraet.json kennt ihn auf Android nicht."""
        dienst = mock.MagicMock(server_address=("127.0.0.1", handy_start.HANDY_ANSCHLUSS))
        with mock.patch.dict(handy_start._zustand, clear=True), mock.patch.dict(os.environ), \
                mock.patch.dict(sys.modules, server=mock.MagicMock()), mock.patch.object(handy_start, "_update_melden"), \
                mock.patch.object(handy_start, "_dienst_erstellen", return_value=(dienst, mock.MagicMock())), \
                mock.patch.object(handy_start.threading, "Thread"):
            handy_start._starten(self.daten, "", UEBERGABE, "drive", None, "android", "geheim")
        self.assertTrue(self._geraet()["abgleich_auto"])


class HuelleMeldetErstwahl(unittest.TestCase):
    """MainActivity merkt eine erste Ordnerwahl dauerhaft, bis Python sie bekommen hat (Prozess-Ende während der Auswahl)."""

    def setUp(self):
        """Quelltext der Activity."""
        with open(JAVA, encoding="utf-8") as f:
            self.java = f.read()

    def test_merker_mit_dem_ordner_geschrieben(self):
        """Im selben edit() wie der Ordner; nur die erste Wahl (oder eine noch nicht übergebene) gilt als neu."""
        self.assertRegex(self.java, r"putString\(ORDNER, uri\.toString\(\)\)\s*\.putBoolean\(ORDNER_NEU, alt\.isEmpty\(\) \|\| e\.getBoolean\(ORDNER_NEU, false\)\)")

    def test_beide_aufrufe_geben_den_merker_und_loeschen_ihn_danach(self):
        self.assertEqual(len(re.findall(r'callAttr\("ziel_setzen"[^;]*getBoolean\(ORDNER_NEU, false\)\);\s*\n\s*\w+\.edit\(\)\.remove\(ORDNER_NEU\)', self.java)), 2)


if __name__ == "__main__":
    unittest.main()
