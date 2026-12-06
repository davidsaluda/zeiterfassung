# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Update-Prüfung (update.py, funktionen.md 8.1 und 8.3): Ergänzungen zu test_daten_kern.UpdatePruefung und test_kern_routen.UpdatePruefung.
Alle Werte sind erfunden; es gibt keine Anfrage ins Netz."""
import io
import json
import tempfile
import unittest
from datetime import date
from unittest import mock

from daten import sicherung, update


class VersionNurAsciiZiffern(unittest.TestCase):
    """Fund der Prüfung K2 Welle 1: „\\d“ passt ohne re.ASCII auch auf andere Ziffern (z. B. arabisch-indisch). So ein Wert aus dem Kopf einer
    fremden Sync-Datei läge als Text über jeder echten Version und bliebe als „neuer“ gemerkt (sync._hoehere_version)."""

    FREMDE_ZIFFERN = ("٢٠٢٦١١٢٠.٠٧٠٠", "２０２６１１２０.０７００", "2026112٠.0700")

    def test_version_form(self):
        for wert in self.FREMDE_ZIFFERN:
            with self.subTest(wert=wert):
                self.assertIsNone(update.VERSION_FORM.fullmatch(wert))
        self.assertIsNotNone(update.VERSION_FORM.fullmatch("20261120.0700"))

    def test_tag(self):
        for wert in self.FREMDE_ZIFFERN:
            with self.subTest(wert=wert):
                self.assertIsNone(update.tag_lesen(('{"tag_name": "v' + wert + '"}').encode("utf-8")))
        self.assertEqual(update.tag_lesen(b'{"tag_name": "v20261120.0700"}'), "20261120.0700")


class NurReleaseApiUndTagName(unittest.TestCase):
    """CLAUDE.md „Update-Prüfung“: pruefen fragt über die echte _anfrage genau einmal RELEASE_API (GET, ohne Daten) und merkt aus der Antwort nur tag_name.
    Die Verbindung ist eine Attrappe von urllib.request.build_opener; es geht nichts ins Netz."""

    ANTWORT = json.dumps({"tag_name": "v20990101.0000", "body": "Text", "html_url": "https://example.invalid/x",
                          "assets": [{"browser_download_url": "https://example.invalid/a.exe"}]}).encode()

    def test_pruefen_ueber_echte_anfrage(self):
        """Genau eine GET-Anfrage an RELEASE_API; gemerkt wird nur tag_name (bei echter eigener Version, unabhängig von der Prüfversion)."""
        gesehen = []

        class Oeffner:
            """Ersatz für den Opener: merkt sich die Anfrage und antwortet mit ANTWORT."""
            def open(oeffner, anfrage, timeout=None):
                """Ersatz für das Öffnen der Adresse: merkt die Anfrage und liefert die feste Antwort."""
                gesehen.append(anfrage)
                return io.BytesIO(self.ANTWORT)
        with tempfile.TemporaryDirectory() as daten, mock.patch("urllib.request.build_opener", lambda *h: Oeffner()),                 mock.patch.object(update, "VERSION", "20261201.1742"):
            vorher = sicherung.geraet_lesen(daten)
            self.assertEqual(update.pruefen(daten, date(2026, 11, 19)), "20990101.0000")
            nachher = sicherung.geraet_lesen(daten)
        self.assertEqual([(a.get_method(), a.full_url, a.data) for a in gesehen], [("GET", update.RELEASE_API, None)])
        self.assertEqual({k for k in nachher if nachher[k] != vorher[k]}, {"update_versuch", "update_zuletzt", "update_neueste"})
        self.assertNotIn("example.invalid", json.dumps(nachher))


if __name__ == "__main__":
    unittest.main()
