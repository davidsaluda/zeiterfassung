# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team gatefix: Befunde des ersten vollen Design-Laufs (Fokus am Feld „Gültig ab“, Sprung zum Eintrag dieses Geräts,
Höhe des Wiki-Ausschnitts tag/daneben)."""
import os
import re
import sys
import unittest

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
sys.path.insert(0, os.path.join(WURZEL, "app"))
from daten import konfig  # noqa: E402
try:
    from werkzeuge.bauen import wiki_bilder  # noqa: E402
except ImportError:                      # GitHub-Kopie: das Wiki-Werkzeug kommt nicht mit (weitergabe_bauen.OHNE_TESTS)
    wiki_bilder = None
from tests.test_gegen_geraete_2911 import node  # noqa: E402

ARBEITSZEIT_JS = os.path.join(WURZEL, "app", "web", "seiten", "einstellungen_arbeitszeit.js")


def regeln_fehler_feld() -> list:
    """Paare [Textanfang, Feld] aus REGELN_FEHLER_FELD in der Reihenfolge der Datei (formFehler nimmt den ersten Treffer)."""
    with open(ARBEITSZEIT_JS, encoding="utf-8") as f:
        block = re.search(r"const REGELN_FEHLER_FELD = \[(.*?)\];", f.read(), re.S).group(1)
    return re.findall(r'\["([^"]+)", "([^"]+)"\]', block)


def feld_zur_meldung(text: str):
    """Feld, dem formFehler die Meldung text zuordnet (erster passender Textanfang), sonst None."""
    return next((feld for anfang, feld in regeln_fehler_feld() if text.startswith(anfang)), None)


class FokusAmFeldGueltigAb(unittest.TestCase):
    """Befund einstellungen/regeln-ab-datum-fehler: Seit PUT /api/konfig „ab“ nur 1970 bis 2200 annimmt, beginnt die Meldung mit „Gültig ab“;
    die Zuordnung kannte nur „Datum“, also bekam das Datumsfeld weder Fokus noch aria-invalid."""

    def test_meldung_des_dienstes_fuehrt_zum_datumsfeld(self):
        self.assertEqual(feld_zur_meldung(konfig.AB_FEHLER), "#r-ab")

    def test_datum_zu_frueh_fuehrt_weiter_zum_datumsfeld(self):
        self.assertEqual(feld_zur_meldung("Datum zu früh"), "#r-ab")

    def test_dienst_meldet_leeres_datum_mit_dieser_meldung(self):
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.ab_datum("")
        self.assertEqual(str(f.exception), konfig.AB_FEHLER)


@unittest.skipIf(wiki_bilder is None, "Wiki-Werkzeug nicht in dieser Kopie")
class WikiAusschnittTagDaneben(unittest.TestCase):
    """Befund tag/daneben: Der Ausschnitt „aufbau-tag-daneben“ nahm ganz #inhalt (mit Gleitzeit-Verlauf, 1054 px, höchstens 900).
    Die Bildunterschrift im Wiki („der gewählte Tag steht rechts zum Bearbeiten“) braucht nur Kopf, Einträge des Tags und die Spalte daneben."""

    def test_ausschnitt_ohne_ganzen_inhalt(self):
        teile = [t.strip() for t in wiki_bilder.WIKI_AUSSCHNITT["aufbau-tag-daneben"]["element"].split(",")]
        self.assertNotIn("#inhalt", teile)
        self.assertIn("#tag-daneben", teile)
        self.assertIn("#inhalt .kopf", teile)


class SprungNachDemNaechstenBild(unittest.TestCase):
    """Befund sync/dieses-geraet bei 1920 px: Ein Hinweis über dem Eintrag brach nach dem ersten Bild um, der sofortige Sprung lag dann 72 px zu weit
    unten (Eintrag über dem oberen Rand). Markiert wird sofort, gesprungen erst nach zwei Bildern (requestAnimationFrame), wenn das Layout steht."""

    VORAB = ("let BILDER = []; requestAnimationFrame = f => BILDER.push(f); const bild = () => BILDER.splice(0).forEach(f => f());"
             "HASH = '#/sync/geraet'; seiteSync(); DOM['#sync-dieses-geraet'] = eintrag(); syncZumGeraet();")

    def test_markiert_sofort_springt_noch_nicht(self):
        r = node("{klassen: [...DOM['#sync-dieses-geraet'].klassen], GEZEIGT, ERSETZT}", self.VORAB)
        self.assertEqual(r, {"klassen": ["markiert"], "GEZEIGT": [], "ERSETZT": ["#/sync"]})

    def test_springt_nach_zwei_bildern_genau_einmal(self):
        r = node("[GEZ1, GEZEIGT]", self.VORAB + " bild(); const GEZ1 = [...GEZEIGT]; bild(); bild();")
        self.assertEqual(r, [[], ["sync-dieses-geraet"]])


if __name__ == "__main__":
    unittest.main()
