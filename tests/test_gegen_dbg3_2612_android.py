# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 3 (26.12.2026) zur Android-Hülle: Kamera-Anfrage des WebView. MainActivity wird nur als Text geprüft."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402


class KameraAnfrage(unittest.TestCase):
    """Der WebView bricht eine offene Anfrage selbst ab (Seite neu geladen, Strom beendet). Danach wirft grant() und deny() eine
    IllegalStateException; sie beendete die Hülle, sobald die Person den Dialog beantwortet oder eine zweite Anfrage kommt."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))

    def test_abgebrochene_anfrage_wird_vergessen(self):
        """onPermissionRequestCanceled leert kameraAnfrage, sonst wird die tote Anfrage später beantwortet."""
        self.assertIn("public void onPermissionRequestCanceled(PermissionRequest", self.java)
        rumpf = _rumpf(self.java, "public void onPermissionRequestCanceled(PermissionRequest")
        self.assertRegex(rumpf, r"kameraAnfrage\s*=\s*null")

    def test_antwort_nur_ueber_geschuetzte_hilfe(self):
        """Jede Antwort an die Kamera-Anfrage läuft über eine Hilfe, die IllegalStateException abfängt (schon beantwortet oder abgebrochen)."""
        roh = re.findall(r"kameraAnfrage\.(?:grant|deny)\(", self.java)
        self.assertEqual(roh, [], "kameraAnfrage wird direkt beantwortet")
        hilfe = self.java.split("private static void kameraAntworten(")[1].split("\n    }")[0]
        self.assertIn("catch (IllegalStateException", hilfe)
        self.assertIn("grant(", hilfe)
        self.assertIn("deny()", hilfe)

    def test_kein_rohes_antworten_ausserhalb_der_hilfe(self):
        """Auch die Anfrage-Variable im Rückruf (fremde Herkunft, Kamera aus) antwortet nur über kameraAntworten."""
        ausserhalb = self.java.split("private static void kameraAntworten(")[0] + self.java.split("private static void kameraAntworten(")[1].split("\n    }", 1)[1]
        self.assertEqual(re.findall(r"\banfrage\.(?:grant|deny)\(", ausserhalb), [], "anfrage wird direkt beantwortet")


class WolkeAenderungszeitNull(unittest.TestCase):
    """Änderungszeit 0 gilt wie null als unbekannt (Durchgang 2), auch beim Vergleich je Lauf."""

    def test_nur_eine_stelle_liest_die_aenderungszeit_aus_dem_ordner(self):
        """Gäbe es eine zweite Leseart ohne die Nullprüfung, käme bei Anbietern mit 0 ein neuer Stand wieder nicht an."""
        wolke = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "Wolke.java"))
        stellen = [z for z in wolke.splitlines() if "getLong(2)" in z]
        self.assertTrue(stellen, "keine Leseart der Änderungszeit gefunden")
        for zeile in stellen:
            self.assertRegex(zeile, r"isNull\(2\)|getLong\(2\)\s*==\s*0", "Änderungszeit ohne Nullprüfung gelesen")


if __name__ == "__main__":
    unittest.main()
