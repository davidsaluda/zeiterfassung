# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherungs-Erinnerung (zutun_sicherung_tage): „Voreinstellung laden“ zeigt die wirksame Zahl, und die wirksame Zahl speichern ändert nichts."""
import unittest

from daten import konfig


class SicherungTageVorgabe(unittest.TestCase):
    """Die Vorgabe 0 bedeutet SICHERUNG_TAGE; die Oberfläche kennt nur die wirksame Zahl."""

    def test_voreinstellung_zeigt_wirksame_zahl(self):
        """standard.zutun_sicherung_tage war 0 (außerhalb des Steppers, min 1): jetzt wie werte die wirksame Zahl."""
        with konfig.eigener_stand():
            u = konfig.uebersicht()
        self.assertEqual(u["standard"]["zutun_sicherung_tage"], konfig.SICHERUNG_TAGE)
        self.assertEqual(u["werte"]["zutun_sicherung_tage"], konfig.SICHERUNG_TAGE)

    def test_wirksame_zahl_wird_als_vorgabe_gespeichert(self):
        """Das Formular schickt 60 statt 0: gespeichert wird weiter 0, sonst entstünde eine neue Fassung im Sync."""
        self.assertEqual(konfig.pruefen({"zutun_sicherung_tage": konfig.SICHERUNG_TAGE}), {"zutun_sicherung_tage": 0})
        self.assertEqual(konfig.pruefen({"zutun_sicherung_tage": 45}), {"zutun_sicherung_tage": 45})

    def test_speichern_ohne_aenderung_legt_keine_version_an(self):
        """Alle Werte unverändert aus uebersicht zurückschicken (ab heute): Versionen und Regeln bleiben gleich."""
        with konfig.eigener_stand(kopie=True):
            u = konfig.uebersicht()
            vorher = konfig._zum_speichern()
            konfig.aendern({k: v for k, v in u["werte"].items() if k != konfig.SICHERUNG_ROT_FELD}, "ab_heute")
            self.assertEqual(konfig._zum_speichern(), vorher)


if __name__ == "__main__":
    unittest.main()
