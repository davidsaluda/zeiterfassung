# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team Kachel-Woche-Update: bestätigte Funde aus Phase 5 (Update-Prüfung, Kachel „Diese Woche“, Prüfzustände).
Alle Werte sind erfunden; es gibt keine Anfrage ins Netz."""
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daten import sicherung, update  # noqa: E402
from test_uebersicht_kacheln import TAG, WOCHE, laeuft, node, text  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")

NEUERE = "29990101.0000"


class UpdateSchaltenBehaeltVersion(unittest.TestCase):
    """Fund „Aus- und Wiedereinschalten verwirft die bekannte neueste Version“: Nach Aus und An muss der Hinweis gleich wieder da sein,
    ohne neue Anfrage (die letzte Antwort ist noch keine 30 Tage alt)."""

    def setUp(self):
        """Datenordner mit gemerkter neuerer Version; eigene Version echt gesetzt (unabhängig von der Prüfversion, Plan 8a)."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        version = unittest.mock.patch.object(update, "VERSION", "20261201.1742")
        version.start()
        self.addCleanup(version.stop)
        self.daten = os.path.join(self.t.name, "daten")
        os.makedirs(self.daten)
        self.heute = date(2026, 12, 1)
        sicherung.geraet_aendern(self.daten, update_neueste=NEUERE, update_zuletzt=self.heute.isoformat())

    def test_aus_versteckt_hinweis(self):
        self.assertIsNone(update.hinweis(update.schalten(self.daten, False)))

    def test_aus_und_an_zeigt_hinweis_wieder(self):
        update.schalten(self.daten, False)
        g = update.schalten(self.daten, True)
        self.assertEqual(update.hinweis(g), NEUERE)
        self.assertFalse(update.faellig(g, self.heute))


@MIT_NODE
class KachelWocheWieKarte(unittest.TestCase):
    """Fund „Kachel Diese Woche zählt laufende Uhr an freiem Tag und vor ab mit, Karte der Woche nicht“: Heute (18.11.2026) frei oder vor „ab“
    bucht „Gehen“ ins Freizeitkonto; die Kachel bleibt dann wie die Karte auf den gebuchten Werten und zählt im Takt nicht weiter."""

    def kachel(self, **tag):
        """Rendert die Kachel „Diese Woche“ mit einem geänderten Tag bei laufender Uhr (120 Minuten) und liefert das Ergebnis aus Node."""
        woche = {**WOCHE, "tage": [{**TAG, **tag}]}
        return node(f"wocheKachel({json.dumps(woche)}, 47)", stempel=laeuft(), lauf_min=120)

    def test_freier_tag_zaehlt_nicht(self):
        html = self.kachel(frei=True, soll_min=0, arbeit_min=0)
        self.assertIn(">13:12<", html)
        self.assertIn("Saldo dieser Woche −02:28", text(html))
        self.assertNotIn('id="gz-kw"', html)                        # kein Weiterzählen im Takt (gleitzeitLaufend, uebersichtLaufend)
        self.assertNotIn('id="gz-saldo-kw"', html)

    def test_vor_beginn_zaehlt_nicht(self):
        html = self.kachel(vor_beginn=True)
        self.assertIn(">13:12<", html)
        self.assertNotIn('id="gz-kw"', html)

    def test_arbeitstag_zaehlt_weiter_mit(self):
        html = self.kachel()
        self.assertIn('id="gz-kw" data-min="792">15:12<', html)
        self.assertIn("Saldo dieser Woche −00:28", text(html))

    def test_gleiche_regel_wie_karte(self):
        """Kachel und Karte fragen dieselbe Funktion: frei, vor „ab“, Arbeitstag, Tag nicht in der Woche."""
        for tag, erwartet in (({}, True), ({"frei": True}, False), ({"vor_beginn": True}, False), ({"datum": "2026-11-17"}, False)):
            with self.subTest(tag=tag):
                self.assertEqual(node(f"uhrZaehltInWoche({json.dumps([{**TAG, **tag}])})"), erwartet)


if __name__ == "__main__":
    unittest.main()
