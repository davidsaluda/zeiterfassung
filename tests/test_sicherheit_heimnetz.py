# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""S2-Teil „Netz“ (Entscheidung des Entwicklers 09.12.2026): Die Freigaben 8793 und 8794 öffnen von selbst nur in einem Netz, das die Person einmal
bestätigt hat („Ist das dein Heimnetz?“). Erkannt an der eigenen Adresse und, wo ohne Zusatzrechte lesbar (Windows), an der Kennung des Routers:
Ein fremdes WLAN, das dieselbe Adresse vergibt, gilt so nicht als zu Hause. Nur Wegwerf-Ordner und 127.0.0.1."""
import os
import tempfile
import unittest
import unittest.mock

from routen import anschluesse
from daten import sicherung

HIER = "127.0.0.1"
VPN = "127.0.0.2"                                                    # erfundene zweite Adresse (VPN)
ROUTER_A, ROUTER_B = "a0b1c2d3e4f5", "0a1b2c3d4e5f"                  # erfundene Kennungen


class MitFreigabe(unittest.TestCase):
    """Ordner mit Sync-Schlüssel und gemerkter Freigabe an HIER; 8793 auf freiem Anschluss, Handler gesetzt."""

    def setUp(self):
        """Wegwerf-Ordner, Freigabe gemerkt, Netz und Router vorgetäuscht."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        for ziel in (unittest.mock.patch.dict(anschluesse._freigabe, {"dienst": None, "handler": None}),
                     unittest.mock.patch.dict(os.environ, HO_PLATTFORM="android"),
                     unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER]),
                     unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER)):
            ziel.start()
            self.addCleanup(ziel.stop)
        self.router = ROUTER_A
        r = unittest.mock.patch.object(anschluesse, "router_kennung", side_effect=lambda: self.router)
        r.start()
        self.addCleanup(r.stop)
        port, anschluesse.FREIGABE_PORT = anschluesse.FREIGABE_PORT, 0
        self.addCleanup(setattr, anschluesse, "FREIGABE_PORT", port)
        self.addCleanup(anschluesse.freigabe_schalten, None, False)
        sicherung.geraet_aendern(self.ordner, salz="00" * 16, schluessel="11" * 32, freigabe=HIER)
        anschluesse._freigabe["handler"] = type("H", (), {"daten_ordner": self.ordner})

    def offen(self) -> bool:
        """Ein Durchgang der Automatik -> ist 8793 danach offen?"""
        anschluesse.freigabe_angleichen(self.ordner)
        return anschluesse._freigabe["dienst"] is not None


class NurBestaetigtesNetz(MitFreigabe):
    """Ohne Bestätigung bleibt 8793 zu und die Karte fragt; nach „Ja“ öffnet er."""

    def test_unbestaetigt_zu_und_rueckfrage(self):
        self.assertFalse(self.offen())
        self.assertTrue(anschluesse.netz_frage(self.ordner))

    def test_bestaetigen_oeffnet(self):
        anschluesse.netz_bestaetigen(self.ordner)
        self.assertTrue(self.offen())
        self.assertFalse(anschluesse.netz_frage(self.ordner))

    def test_fremdes_wlan_mit_gleicher_adresse_bleibt_zu(self):
        anschluesse.netz_bestaetigen(self.ordner)
        self.router = ROUTER_B
        self.assertFalse(self.offen())
        self.assertTrue(anschluesse.netz_frage(self.ordner))
        self.router = ROUTER_A
        self.assertTrue(self.offen())

    def test_router_nicht_lesbar_adresse_genuegt(self):
        """Android und andere ohne lesbare Router-Kennung: die bestätigte Adresse genügt (wie bisher, aber einmal bestätigt)."""
        self.router = ""
        self.assertFalse(self.offen())
        anschluesse.netz_bestaetigen(self.ordner)
        self.assertTrue(self.offen())

    def test_mit_router_bestaetigt_gilt_nicht_ohne_lesbare_kennung(self):
        """Windows ohne ARP-Eintrag (Kennung kurz leer): ein mit Router bestätigtes Netz gilt dann nicht, 8793 bleibt zu (nicht fail-open)."""
        anschluesse.netz_bestaetigen(self.ordner)
        self.router = ""
        self.assertFalse(self.offen())
        self.router = ROUTER_A
        self.assertTrue(self.offen())

    def test_ja_bestaetigt_die_freigabe_adresse_auch_mit_vpn(self):
        """WLAN mit VPN: bevorzugt ist die VPN-Adresse, die Freigabe liegt auf der WLAN-Adresse; „Ja“ bestätigt die gemerkte, die gerade da ist."""
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER, VPN]),                 unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=VPN):
            anschluesse.netz_bestaetigen(self.ordner)
            self.assertFalse(anschluesse.netz_frage(self.ordner))
            self.assertTrue(self.offen())

    def test_ohne_router_bestaetigt_gilt_nicht_wenn_er_lesbar_wird(self):
        """Unter Windows fehlte beim „Ja“ der ARP-Eintrag: Sobald die Kennung lesbar ist, fragt die Karte noch einmal und merkt sie dann."""
        self.router = ""
        anschluesse.netz_bestaetigen(self.ordner)
        self.router = ROUTER_A
        self.assertTrue(anschluesse.netz_frage(self.ordner))
        anschluesse.netz_bestaetigen(self.ordner)
        self.assertFalse(anschluesse.netz_frage(self.ordner))

    def test_ohne_netz_keine_rueckfrage(self):
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[]):
            self.assertFalse(anschluesse.netz_frage(self.ordner))

    def test_hoechstens_einige_netze(self):
        for i in range(anschluesse.NETZE_MAX + 5):
            self.router = f"{i:012x}"
            anschluesse.netz_bestaetigen(self.ordner)
        self.assertEqual(len(sicherung.geraet_lesen(self.ordner)["netze"]), anschluesse.NETZE_MAX)



class RouterNurWennNoetig(MitFreigabe):
    """Die Router-Abfrage (unter Windows ≈ 20 ms) läuft nur, wenn eine gemerkte Freigabe-Adresse zu diesem Gerät passt."""

    def test_ohne_freigabe_keine_abfrage(self):
        sicherung.geraet_aendern(self.ordner, freigabe=False)
        with unittest.mock.patch.object(anschluesse, "router_kennung") as r:
            self.assertFalse(anschluesse.netz_frage(self.ordner))
        r.assert_not_called()

    def test_fremde_adresse_keine_abfrage(self):
        sicherung.geraet_aendern(self.ordner, freigabe=VPN)
        with unittest.mock.patch.object(anschluesse, "router_kennung") as r:
            self.assertFalse(anschluesse.netz_frage(self.ordner))
        r.assert_not_called()

    def test_passende_adresse_fragt_und_antwortet_wie_vorher(self):
        with unittest.mock.patch.object(anschluesse, "router_kennung", side_effect=lambda: self.router) as r:
            self.assertTrue(anschluesse.netz_frage(self.ordner))
            anschluesse.netz_bestaetigen(self.ordner)
            self.assertFalse(anschluesse.netz_frage(self.ordner))
        self.assertTrue(r.called)


class RouterKennung(unittest.TestCase):
    """Die echte Abfrage ohne Vortäuschung."""

    def test_router_kennung_ohne_rechte(self):
        """Die echte Kennung: Text aus Hex-Ziffern oder leer, nie ein Fehler (unter Windows aus der ARP-Tabelle, sonst leer)."""
        kennung = anschluesse.router_kennung()
        self.assertRegex(kennung, r"^([0-9a-f]{12})?$")


if __name__ == "__main__":
    unittest.main()
