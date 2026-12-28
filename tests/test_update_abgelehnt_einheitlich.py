# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Eine abgelehnte oder schon installierte Version: Knopf (jetzt_pruefen), stand().neuer und hinweis() geben dieselbe Antwort."""
import json
import tempfile
import unittest
from datetime import date
from unittest import mock

from daten import sicherung, update

EIGENE = "20261201.1000"
HOEHER = "20991231.2359"
HEUTE = date(2026, 12, 27)


def _antwort(tag):
    """Attrappe der Abfrage: Status 200 mit tag_name."""
    return lambda adresse: (200, json.dumps({"tag_name": "v" + tag, "assets": []}).encode())


class AbgelehnteVersion(unittest.TestCase):
    """Drei Wege, eine Antwort."""

    def _wege(self, **geraet):
        """Rückgabe: (Knopf, stand().neuer, hinweis() ist gesetzt) bei gemeldeter Version HOEHER."""
        with tempfile.TemporaryDirectory() as daten, mock.patch.object(update, "VERSION", EIGENE):
            sicherung.geraet_aendern(daten, **geraet)
            knopf = update.jetzt_pruefen(daten, HEUTE, _antwort(HOEHER))
            return knopf, update.stand(daten, True)["neuer"], update.hinweis(sicherung.geraet_lesen(daten)) is not None

    def test_abgelehnt_ueberall_aktuell(self):
        self.assertEqual(self._wege(update_abgelehnt=HOEHER), (update.ERGEBNIS_AKTUELL, False, False))

    def test_installiert_ueberall_aktuell(self):
        self.assertEqual(self._wege(update_installiert=HOEHER), (update.ERGEBNIS_AKTUELL, False, False))

    def test_nicht_abgelehnt_ueberall_neu(self):
        self.assertEqual(self._wege(), (update.ERGEBNIS_NEU, True, True))


if __name__ == "__main__":
    unittest.main()
