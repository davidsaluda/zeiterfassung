# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Hilfe nennt die Schreibweise der Pause von Hand wie die Prüfung im Tag-Blatt (hh:mm, sonst Fehler)."""
import os
import re
import unittest

import server

WEB = os.path.join(os.path.dirname(server.__file__), "web")


def lesen(*teile):
    """Inhalt einer Datei unter app/web."""
    with open(os.path.join(WEB, *teile), encoding="utf-8") as f:
        return f.read()


class HilfePauseForm(unittest.TestCase):
    """Hilfe und Prüfung der Pause von Hand sagen dasselbe."""

    def test_pausen_hilfe_nennt_hhmm(self):
        """Im Eintrag „Pause und Tagesgrenze“ steht, dass die Pause von Hand als hh:mm eingetragen wird."""
        hilfe = lesen("seiten", "hilfe.js")
        eintrag = re.search(r"^  pause: \{.*$", hilfe, re.M).group(0)
        self.assertRegex(eintrag, r"Pause von Hand[^<]*hh:mm")

    def test_tagblatt_prueft_hhmm(self):
        """Das Tag-Blatt lehnt eine unlesbare Pause von Hand mit dem Hinweis auf hh:mm ab."""
        self.assertIn("als hh:mm eintragen", lesen("bausteine", "tagblatt.js"))


if __name__ == "__main__":
    unittest.main()
