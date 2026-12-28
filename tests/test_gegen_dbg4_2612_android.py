# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 4 (26.12.2026) zur Android-Hülle: Kamera-Anfrage (Änderung aus Durchgang 3), nur als Text geprüft."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

KOPF_ANFRAGE = "public void onPermissionRequest(PermissionRequest"
KOPF_ABBRUCH = "public void onPermissionRequestCanceled(PermissionRequest"
KOPF_ANTWORT = "private static void kameraAntworten("


class KameraAnfrageDurchgang4(unittest.TestCase):
    """Greift die Änderung aus Durchgang 3 von anderen Seiten an: Herkunft, Rechte, Zustand der offenen Anfrage."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))

    def test_abbruch_ist_override(self):
        """Ohne @Override würde ein Tippfehler im Namen den Rückruf still unwirksam machen."""
        self.assertRegex(self.java, r"@Override\s+" + re.escape(KOPF_ABBRUCH))

    def test_abbruch_vergleicht_vor_dem_leeren(self):
        """Eine fremde, abgebrochene Anfrage darf die offene neue nicht vergessen machen."""
        rumpf = _rumpf(self.java, KOPF_ABBRUCH)
        self.assertRegex(rumpf, r"if\s*\(\s*kameraAnfrage\s*==\s*anfrage\s*\)")

    def test_anfrage_wird_nur_an_einer_stelle_gemerkt(self):
        """Nur der Weg ohne Kamera-Recht merkt sich die Anfrage; sonst bliebe eine beantwortete Anfrage hängen."""
        self.assertEqual(len(re.findall(r"kameraAnfrage\s*=\s*anfrage\s*;", self.java)), 1)

    def test_nach_der_antwort_wird_geleert(self):
        """Nach dem Dialog-Ergebnis steht kameraAnfrage wieder auf null (zweite Antwort wäre ein Fehler).

        Reiner Textvergleich wie in test_sicherheit_android: Leerraum ist erlaubt, damit ein Umbruch das Ergebnis nicht kippt.
        """
        rumpf = _rumpf(self.java, "public void onRequestPermissionsResult(")
        self.assertRegex(rumpf, r"kameraAntworten\(\s*kameraAnfrage\s*,\s*false\s*\)\s*;\s*\}\s*kameraAnfrage\s*=\s*null")

    def test_gewaehrt_wird_nur_die_kamera(self):
        """Nie Mikrofon oder andere Rechte: grant nennt genau RESOURCE_VIDEO_CAPTURE."""
        hilfe = self.java.split(KOPF_ANTWORT)[1].split("\n    }")[0]
        self.assertEqual(re.findall(r"grant\(([^;]*)\);", hilfe), ["new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE}"])
        self.assertNotIn("AUDIO", hilfe)

    def test_herkunft_und_ressource_pruefung_bleibt(self):
        """Fremde Herkunft oder andere Ressource als Kamera wird abgelehnt, bevor irgendein Recht geprüft wird."""
        rumpf = _rumpf(self.java, KOPF_ANFRAGE)
        pruefung = rumpf.split("kameraAntworten(anfrage, false);")[0]
        self.assertIn("RESOURCE_VIDEO_CAPTURE", pruefung)
        self.assertIn("eigeneAdresse", pruefung)
        self.assertNotIn("checkSelfPermission", pruefung)

    def test_meldung_der_hilfe_ohne_einzelheiten(self):
        """Das Protokoll der abgefangenen Ausnahme nennt keine Daten (kein Ausnahmetext, keine Herkunft)."""
        hilfe = self.java.split(KOPF_ANTWORT)[1].split("\n    }")[0]
        protokoll = re.findall(r"Log\.\w+\([^;]*\);", hilfe)
        self.assertEqual(len(protokoll), 1)
        self.assertNotIn("anfrage", protokoll[0])
        self.assertNotIn("getOrigin", protokoll[0])

    def test_ohne_kamera_recht_im_manifest_nichts_neues(self):
        """Das Manifest bleibt bei genau einem Kamera-Recht und optionaler Kamera (Geräte ohne Kamera)."""
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.assertEqual(manifest.count("android.permission.CAMERA"), 1)
        self.assertRegex(manifest, r'android\.hardware\.camera"\s+android:required="false"')


if __name__ == "__main__":
    unittest.main()
