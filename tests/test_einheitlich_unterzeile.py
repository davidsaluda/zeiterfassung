# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Einheitlichkeit D27: Die Unterzeile (<small>) einer Listenzeile ist gedämpft und klein, egal ob die Beschriftung
in <span class="bez"> oder in einem schlichten <span>Text<br><small>…</small></span> steht (Schalter-Zeilen, Geräteliste)."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402

UNTERZEILEN = (".zeile .bez small", ".zeile>span>small", ".sync-geraet>small")
GEDAEMPFT = ("font-size:var(--schrift-2)", "color:var(--mut)")


def regeln_fuer(css: str, selektor: str) -> list:
    """Deklarationsblöcke aller Regeln, deren Selektorliste den Selektor genau enthält (Leerzeichen um > zählen nicht)."""
    gefunden = []
    for liste, block in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        teile = [re.sub(r"\s*>\s*", ">", t.strip()) for t in liste.split(",")]
        if selektor in teile:
            gefunden.append(block.replace(" ", ""))
    return gefunden


class Unterzeile(unittest.TestCase):
    """Eine Regel für alle Unterzeilen in Listenzeilen statt zwei Muster."""

    def test_unterzeile_gedaempft(self):
        """Jede Form der Unterzeile hat Größe --schrift-2 und Farbe --mut (erbt sonst --tx und wirkt so hell wie die Beschriftung)."""
        css = webtext.lesen("grundlage.css")
        for selektor in UNTERZEILEN:
            with self.subTest(selektor=selektor):
                bloecke = regeln_fuer(css, selektor)
                self.assertTrue(bloecke, f"keine Regel für {selektor}")
                for wert in GEDAEMPFT:
                    self.assertTrue(any(wert in b for b in bloecke), f"{selektor} ohne {wert}")


if __name__ == "__main__":
    unittest.main()
