# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hilfe-Prüfung Dauer 11 (Häufige Fragen, Erste Schritte): Aussagen gegen Code und Oberfläche."""
import os
import re
import unittest

import server

WEB = os.path.join(os.path.dirname(server.__file__), "web")


def eintrag(schluessel):
    """Zeile eines Hilfe-Eintrags aus app/web/seiten/hilfe.js."""
    with open(os.path.join(WEB, "seiten", "hilfe.js"), encoding="utf-8") as f:
        return re.search(r"^  %s: \{.*$" % schluessel, f.read(), re.M).group(0)


class HilfeDauer11A(unittest.TestCase):
    """Je Abweichung ein Satz im passenden Eintrag."""

    def test_gleittag_bearbeiten_nur_am_handy(self):
        """Der Knopf Bearbeiten gibt es nur am Handy (tag.js: zeitDaneben), am Rechner steht das Formular daneben."""
        self.assertIn("Am Handy tippst du auf <b>Bearbeiten</b>", eintrag("faq_gleittag"))

    def test_ansparen_hoechstens_haelfte(self):
        """Angespart wird höchstens die Hälfte des Jahresanspruchs (urlaub.ANSPAR_ANTEIL) und 15 Tage."""
        self.assertIn("die Hälfte des Jahresurlaubs", eintrag("faq_urlaub_uebertragen"))

    def test_sync_passwort_neuer_speicherort(self):
        """Ein neues Sync-Passwort legt die App nur fest, wo noch keine Sync-Dateien liegen (sync.js: SYNC_DATEIEN_DA)."""
        self.assertIn("neuen, leeren Speicherort", eintrag("faq_sync_passwort"))
