# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abnahme 16.12.2026, Thema Exporte: Druckbild der Monatsseite und Vorschau „Alle erfassten Tage“."""
import json
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))

from webtext import lesen  # noqa: E402


class MonatDruck(unittest.TestCase):
    """Der Link „Monatsübersicht als PDF“ zeigt eine Server-Adresse und gehört nicht aufs Papier."""

    def test_pdf_link_keindruck(self):
        self.assertIn('<a class="leise pdf keindruck" href="${pdf}">Monatsübersicht als PDF</a>', lesen("seiten/monat.js"))


class AlleVorschau(unittest.TestCase):
    """Arbeitstage (Art "") zeigen in der Vorschau „Arbeitstag“ wie die Suche, nicht „–“."""

    def test_arbeitstag_statt_strich(self):
        quelle = lesen("seiten/export.js")
        funktion = re.search(r"function alleVorschau\(tage\) \{.*?\n\}\n", quelle, re.S)[0]
        konstanten = "".join(re.findall(r"^const EXPORT_[A-Z_]+ = [^;]+;", quelle, re.M))
        stubs = ('const ARTEN = {"": "–", urlaub: "Erholungsurlaub"}, de = d => d, zeitText = m => String(m), '
                 'vorschauTabelle = (k, z) => JSON.stringify(z);')
        tage = json.dumps([{"datum": "2026-03-02", "art": "", "ho_minuten": 60, "dienststelle_minuten": 0},
                           {"datum": "2026-03-03", "art": "urlaub", "ho_minuten": 0, "dienststelle_minuten": 0}])
        lauf = subprocess.run(["node", "-e", stubs + konstanten + funktion + f"console.log(alleVorschau({tage}))"],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        zeilen = json.loads(lauf.stdout)
        self.assertEqual([z[1] for z in zeilen], ["Arbeitstag", "Erholungsurlaub"])


if __name__ == "__main__":
    unittest.main()
