# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Lesefunde 27.12.2026, Spalte „Tag“ am Rechner: nach Kommen/Gehen/Pause lädt sie den neuen Stand (sonst löscht „Speichern“ die Buchung),
und „+ neuer Eintrag“ ohne Eingabe gilt in der Spalte nicht als Änderung. Prüft den Quelltext; alle Werte sind erfunden."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402


class SpalteNachStempeln(unittest.TestCase):
    """Die Tag-Spalte am Rechner folgt einer Buchung der Stempeluhr."""

    def test_stempeluebernehmen_laedt_ungeaenderte_spalte_neu(self):
        """Ohne Neuladen zeigt die Spalte nach „Gehen“ leere Felder und „Speichern“ überschreibt die Buchung."""
        kopf = block(lesen("stempeluhr.js"), "function stempelUebernehmen(")
        self.assertIn("tagSpalteAuffrischen", kopf)

    def test_auffrischen_laesst_eingaben_in_ruhe(self):
        """Eine Spalte mit ungesicherter Eingabe bleibt stehen; die Rückfrage beim Speichern fängt den neuen Stand ab."""
        rumpf = block(lesen("bausteine/tagblatt.js"), "async function tagSpalteAuffrischen(")
        self.assertIn("dataset.geaendert", rumpf)
        self.assertIn("tagBearbeiten(", rumpf)


class NeuerEintragOhneEingabe(unittest.TestCase):
    """Ein neuer Tag mit leerem Block gilt nicht als geändert."""

    def test_leerer_block_ist_auch_in_der_spalte_keine_aenderung(self):
        js = lesen("bausteine/tagblatt.js")
        zeile = next(z for z in js.splitlines() if '$("#e-plus").click();' in z and "blattWache = null" in z)
        self.assertIn("delete ziel.dataset.geaendert", zeile)


if __name__ == "__main__":
    unittest.main()
