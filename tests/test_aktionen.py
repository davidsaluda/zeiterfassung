# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Jeder Name in AKTIONEN und WECHSEL (app/web/anlauf.js) ist in der Oberfläche definiert.
Grund (22.11.2026): Ein Zusammenführen ließ den gelöschten Namen „lizenzZeigen“ in AKTIONEN stehen; die Kurzschreibweise wirft dann
beim Laden einen ReferenceError, und die ganze Oberfläche bleibt leer."""
import pathlib
import re
import unittest

WEB = pathlib.Path(__file__).resolve().parent.parent / "app" / "web"


class AktionenSindDefiniert(unittest.TestCase):
    """Prüft die Tabellen der Klick- und Wechsel-Aktionen gegen die Definitionen aller Skripte der Oberfläche."""

    def test_jeder_name_hat_eine_definition(self):
        """Fehlt eine Funktion oder Konstante zu einem Namen, nennt der Test sie."""
        quelle = "\n".join(p.read_text(encoding="utf-8") for p in WEB.rglob("*.js"))
        for tabelle in ("AKTIONEN", "WECHSEL"):
            treffer = re.search(r"const " + tabelle + r" = \{([^}]*)\}", quelle)
            self.assertIsNotNone(treffer, tabelle)
            namen = [n.strip() for n in treffer.group(1).split(",") if n.strip()]
            fehlt = [n for n in namen if not re.search(r"(function\s+" + re.escape(n) + r"\b|(const|let|var)\s+" + re.escape(n) + r"\s*=)", quelle)]
            self.assertEqual(fehlt, [], f"{tabelle}: Namen ohne Definition")


if __name__ == "__main__":
    unittest.main()
