# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hilfe Auswertung und Datenschutz stimmt mit der App überein (Zeilenprüfung Dauer 11, Team hilfe-d)."""
import os
import re
import unittest

import server

WEB = os.path.join(os.path.dirname(server.__file__), "web")


def eintrag(schluessel):
    """Zeile eines Hilfe-Eintrags aus app/web/seiten/hilfe.js."""
    with open(os.path.join(WEB, "seiten", "hilfe.js"), encoding="utf-8") as f:
        return re.search(r"^  %s: \{.*$" % schluessel, f.read(), re.M).group(0)


class HilfeAuswertungDatenschutz(unittest.TestCase):
    """Je gefundener Abweichung ein Satz im passenden Eintrag."""

    def test_jahresrueckblick_tabelle_immer(self):
        """Jahr: die Monatstabelle steht immer da, auch ohne PDF (Tabelle und Tabelle, PDF nur ein Knopf)."""
        e = eintrag("jahresrueckblick")
        self.assertNotRegex(e, r"\[\[sonst\]\] Darunter stehen alle Monate")
        self.assertRegex(e, r"Darunter stehen alle Monate als Tabelle\.\[\[ex_pdf\]\]")

    def test_uebersicht_zeitraeume(self):
        """Übersicht: Kranktage stehen als Zeiträume mit Attest-Datum, nicht einzeln."""
        e = eintrag("uebersicht")
        self.assertNotIn("einzeln mit Attest-Datum", e)
        self.assertIn("Zeiträume", e)

    def test_nachweis_beginn_und_ende(self):
        """Monatsnachweis: Schalter „mit Beginn und Ende“ nimmt Kommen, Gehen und Pause dazu."""
        self.assertIn("mit Beginn und Ende", eintrag("monatsnachweis"))

    def test_nachweis_zeitumstellung_beispiel(self):
        """Monatsnachweis: in der Datei steht Gehen nach Mitternacht als „(+1)“, nicht als 28:00."""
        self.assertIn("04:00 (+1)", eintrag("monatsnachweis"))

    def test_datenschutz_test_mail(self):
        """Datenschutz: auch die Test-Mail des Admins an sich selbst ist genannt."""
        self.assertIn("Test-Mail", eintrag("datenschutz"))


if __name__ == "__main__":
    unittest.main()
