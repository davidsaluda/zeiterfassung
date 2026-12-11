# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehler 09.12.2026: „Für diesen Tag eintragen“ (Leerkarte der Seite Tag) und „+ neuer Eintrag“ öffneten das Formular am Rechner zwischen 900 und
1179 px Breite unter der Ansicht (grundlage.css: die Spalte #tag-daneben rückt dort unter die Ansicht), außerhalb des Fensters; man musste von Hand rollen.
Gemessen mit Headless-Chrome bei 950, 1024 und 1100 px: Überschrift des Formulars 1071 px von oben bei 700 px Fensterhöhe, Fokus auf body.
Das Layout selbst prüft die Design-Prüfung (Zustand tag/leer-anderer-tag), hier steht, was am DOM hängt: Ausschnitte des Quelltexts."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402

TAGBLATT, ZEITNAVI = "bausteine/tagblatt.js", "bausteine/zeitnavi.js"


class FormularKommtInsBild(unittest.TestCase):
    """Nach dem Öffnen rollt die Seite zum Formular und der Fokus steht auf seiner Überschrift."""

    def test_eintrag_neu_bringt_formular_ins_bild(self):
        f = block(lesen(TAGBLATT), "async function eintragNeu(")
        self.assertIn("tagBearbeiten(datum, true)", f)
        self.assertIn("formularFokus()", f)
        self.assertLess(f.index("tagBearbeiten(datum, true)"), f.index("formularFokus()"))   # erst zeichnen, dann rollen

    def test_formular_fokus_rollt_nur_wenn_noetig_und_ohne_animation(self):
        f = block(lesen(ZEITNAVI), "function formularFokus(")
        self.assertIn("getBoundingClientRect()", f)
        self.assertIn("innerHeight", f)
        self.assertIn('scrollIntoView({block: "start"})', f)      # Überschrift oben, das Formular darunter im Bild
        self.assertNotIn("smooth", f)                               # springt sofort: nichts gegen „Bewegung reduzieren“
        self.assertIn("ueberschriftFokus(h3, {preventScroll: true})", f)

    def test_bearbeiten_ueber_adresse_nutzt_dasselbe(self):
        f = block(lesen(ZEITNAVI), "async function zeitBearbeitenOeffnen(")
        self.assertIn("formularFokus()", f)

    def test_fokus_im_neuen_block_bleibt(self):
        # „+ neuer Eintrag“ an einem Tag mit Zeit setzt den Fokus selbst ins Kommen des neuen Blocks (#e-plus): nicht auf die Überschrift ziehen
        f = block(lesen(ZEITNAVI), "function formularFokus(")
        self.assertIn("contains(document.activeElement)", f)
        self.assertLess(f.index("contains(document.activeElement)"), f.index("scrollIntoView"))

    def test_alter_tag_knopf_oeffnet_sichtbar(self):
        # „Ändern oder leeren“ (Karte eines alten Tages) steht auch am Rechner und öffnet dieselbe Spalte
        tag = lesen("seiten/tag.js")
        self.assertIn('kl("zeitBearbeitenOeffnen", d)}>${ALTER_TAG_KNOPF}', tag)
        self.assertRegex(block(lesen("anlauf.js"), "const AKTIONEN = {"), r"\bzeitBearbeitenOeffnen\b")


if __name__ == "__main__":
    unittest.main()
