# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026 (Kachel „Diese Woche“ und Update-Schalter), unabhängig vom bauenden Team geschrieben.

1) Kachel der Übersicht und Karte der Seite Woche folgen derselben Regel (uhrZaehltInWoche): frei, Feiertag, vor „ab“, heute nicht in der Woche,
   gleiches Datum im Vorjahr, leere Woche; dazu 0 laufende Minuten und die Uhr seit gestern (Mitternacht).
2) update.schalten behält die bekannte neueste Version über Aus und An, ändert keine Zeitstempel, weist falsche Werte ab; der 30-Tage-Abstand
   gilt danach weiter, auch über den Jahreswechsel und den Schalttag.
Alle Werte sind erfunden; es gibt keine Anfrage ins Netz (die Abfrage ist eine Attrappe)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daten import konfig, sicherung, update  # noqa: E402
from test_uebersicht_kacheln import TAG, WOCHE, _zeilen, laeuft, node, text  # noqa: E402
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
NEUERE = "29990101.0000"                  # sicher neuer als jede App-Version
AELTERE = "20000101.0000"                 # sicher älter


def _keine_anfrage(adresse):
    """Attrappe: eine Abfrage darf in diesen Fällen nicht stattfinden."""
    raise AssertionError("unerwartete Abfrage")


class _Geraet(unittest.TestCase):
    """Eigener Datenordner je Test mit gemerkter Antwort von GitHub."""

    def setUp(self):
        """Echte Version gesetzt: unabhängig von der Prüfversion im Arbeitsbaum (Plan 8a)."""
        version = unittest.mock.patch.object(update, "VERSION", "20261201.1742")
        version.start()
        self.addCleanup(version.stop)

    def anlegen(self, neueste=NEUERE, zuletzt=date(2026, 12, 1)):
        """Legt geraet.json an: letzte Antwort am Tag zuletzt mit Version neueste."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.daten = os.path.join(t.name, "daten")
        os.makedirs(self.daten)
        sicherung.geraet_aendern(self.daten, update_neueste=neueste, update_zuletzt=zuletzt.isoformat())


class SchaltenBehaeltVersion(_Geraet):
    """Aus und An verwerfen die gemerkte Version nicht und lösen keine neue Abfrage aus."""

    def test_mehrfach_aus_und_an_behaelt_version(self):
        self.anlegen()
        for _ in range(3):
            update.schalten(self.daten, False)
            g = update.schalten(self.daten, True)
        self.assertEqual(g["update_neueste"], NEUERE)
        self.assertEqual(update.hinweis(g), NEUERE)

    def test_aus_behaelt_version_versteckt_aber_hinweis(self):
        self.anlegen()
        g = update.schalten(self.daten, False)
        self.assertEqual(g["update_neueste"], NEUERE)
        self.assertIsNone(update.hinweis(g))

    def test_schalten_aendert_keine_zeitstempel(self):
        self.anlegen()
        update.schalten(self.daten, False)
        g = update.schalten(self.daten, True)
        self.assertEqual(g["update_zuletzt"], "2026-12-01")

    def test_aeltere_version_bleibt_ohne_hinweis(self):
        self.anlegen(neueste=AELTERE)
        update.schalten(self.daten, False)
        self.assertIsNone(update.hinweis(update.schalten(self.daten, True)))

    def test_stand_nach_aus_und_an(self):
        self.anlegen()
        update.schalten(self.daten, False)
        self.assertFalse(update.stand(self.daten, True)["neuer"])
        update.schalten(self.daten, True)
        s = update.stand(self.daten, True)
        self.assertTrue(s["neuer"])
        self.assertEqual(s["neueste"], NEUERE)

    def test_nach_wiedereinschalten_keine_abfrage_vor_30_tagen(self):
        self.anlegen()
        update.schalten(self.daten, False)
        update.schalten(self.daten, True)
        self.assertEqual(update.pruefen(self.daten, date(2026, 12, 30), anfrage=_keine_anfrage), NEUERE)

    def test_falscher_wert_abgewiesen_und_nichts_geaendert(self):
        self.anlegen()
        for wert in ("ja", 1, 0, None, "false"):
            with self.subTest(wert=wert), self.assertRaises(konfig.Meldung):
                update.schalten(self.daten, wert)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual(g["update_neueste"], NEUERE)
        self.assertTrue(g["update_pruefen"])


class AbstandNachSchalten(_Geraet):
    """Der 30-Tage-Abstand gilt nach Aus und An weiter, an den Grenzen Jahreswechsel und Schalttag."""

    def faellig_nach_schalten(self, zuletzt, heute):
        """Legt die letzte Antwort an, schaltet aus und an und fragt, ob heute abgefragt würde."""
        self.anlegen(zuletzt=zuletzt)
        update.schalten(self.daten, False)
        return update.faellig(update.schalten(self.daten, True), heute)

    def test_jahreswechsel_29_tage_nicht_faellig(self):
        self.assertFalse(self.faellig_nach_schalten(date(2026, 12, 20), date(2027, 1, 18)))

    def test_jahreswechsel_30_tage_faellig(self):
        self.assertTrue(self.faellig_nach_schalten(date(2026, 12, 20), date(2027, 1, 19)))

    def test_schalttag_grenze(self):
        self.assertFalse(self.faellig_nach_schalten(date(2028, 2, 29), date(2028, 3, 29)))
        self.assertTrue(self.faellig_nach_schalten(date(2028, 2, 29), date(2028, 3, 30)))

    def test_abfrage_nach_ablauf_ersetzt_version(self):
        self.anlegen(zuletzt=date(2026, 11, 1))
        update.schalten(self.daten, False)
        update.schalten(self.daten, True)
        neu = "29990202.0000"
        self.assertEqual(update.pruefen(self.daten, date(2026, 12, 1), anfrage=lambda a: (200, json.dumps({"tag_name": "v" + neu}).encode())), neu)


def _mit_laufend(woche: dict, m: int) -> object:
    """wocheMitLaufend(woche, m) aus bausteine/tagblatt.js (Karte der Seite Woche), heute 18.11.2026."""
    tagblatt = lesen("bausteine/tagblatt.js")
    fn = "\n".join([*_zeilen(tagblatt, "const PROZENT_VOLL "), block(tagblatt, "function wocheMitLaufend(")])
    return node(f"(() => {{ {fn}\n return wocheMitLaufend({json.dumps(woche)}, {int(m)}); }})()")


def _woche_karte(tage: list) -> dict:
    """Antwort von GET /woche der laufenden Woche mit Wochenziel 40:00, Ist 13:12."""
    return {"heute_in_woche": True, "ist_soll_min": 792, "saldo_woche_min": -148, "tage": tage,
            "wochenziel": {"ist_min": 792, "soll_min": 2400, "ist": "13:12", "prozent": 33}}


# Fälle für Kachel und Karte: (Name, Tage der Woche, zählt die Uhr mit?)
FAELLE = (
    ("arbeitstag", [TAG], True),
    ("frei", [{**TAG, "frei": True, "soll_min": 0}], False),
    ("feiertag", [{**TAG, "frei": True, "art": "feiertag", "soll_min": 0}], False),
    ("vor_ab", [{**TAG, "vor_beginn": True}], False),
    ("heute_fehlt", [{**TAG, "datum": "2026-11-17"}], False),
    ("vorjahr_gleicher_tag", [{**TAG, "datum": "2025-11-18"}], False),
    ("leere_woche", [], False),
    ("mehrere_tage_heute_frei", [{**TAG, "datum": "2026-11-17"}, {**TAG, "frei": True}], False),
    ("mehrere_tage_heute_arbeit", [{**TAG, "datum": "2026-11-17", "frei": True}, TAG], True),
)


@MIT_NODE
class EineRegelFuerKachelUndKarte(unittest.TestCase):
    """Kachel „Diese Woche“ zählt genau dann live, wenn die Karte der Seite Woche die laufenden Minuten addiert."""

    def test_regel(self):
        for name, tage, erwartet in FAELLE:
            with self.subTest(name):
                self.assertIs(node(f"uhrZaehltInWoche({json.dumps(tage)})"), erwartet)

    def test_kachel_und_karte_stimmen_ueberein(self):
        for name, tage, erwartet in FAELLE:
            with self.subTest(name):
                html = node(f"wocheKachel({json.dumps({**WOCHE, 'tage': tage})}, 47)", stempel=laeuft(), lauf_min=30)
                karte = _mit_laufend(_woche_karte(tage), 30)
                self.assertEqual('id="gz-kw"' in html, erwartet)
                self.assertEqual(karte["ist_soll_min"], 792 + (30 if erwartet else 0))

    def test_karte_frei_aendert_wochenziel_nicht(self):
        karte = _mit_laufend(_woche_karte([{**TAG, "frei": True}]), 600)
        self.assertEqual(karte["wochenziel"]["prozent"], 33)
        self.assertEqual(karte["saldo_woche_min"], -148)


@MIT_NODE
class KachelGrenzfaelle(unittest.TestCase):
    """Kachel „Diese Woche“ an Grenzen: 0 Minuten, Uhr aus, Uhr seit gestern, ohne Modul Gleitzeit, positiver Saldo."""

    def kachel(self, tage, **kw):
        """HTML der Kachel für die Woche mit diesen Tagen."""
        return node(f"wocheKachel({json.dumps({**WOCHE, 'tage': tage})}, 47)", **kw)

    def test_null_laufende_minuten_zeigt_gebuchte_werte(self):
        html = self.kachel([TAG], stempel=laeuft(), lauf_min=0)
        self.assertIn('data-min="792">13:12<', html)

    def test_uhr_aus_arbeitstag_zeigt_gebuchte_werte(self):
        self.assertIn(">13:12<", self.kachel([TAG]))

    def test_uhr_seit_gestern_an_freiem_tag_zaehlt_nicht(self):
        html = self.kachel([{**TAG, "frei": True}], stempel=laeuft(beginn="22:00", datum="2026-11-17", sekunden=14 * 3600), lauf_min=600)
        self.assertIn(">13:12<", html)
        self.assertNotIn('id="gz-kw"', html)

    def test_frei_ohne_gleitzeit_kein_saldo(self):
        html = self.kachel([{**TAG, "frei": True}], konfig={"module_aus": ["gleitzeit"]}, stempel=laeuft(), lauf_min=60)
        self.assertNotIn("Saldo", text(html))
        self.assertIn(">13:12<", html)

    def test_frei_positiver_saldo_mit_vorzeichen_und_farbe(self):
        html = node(f"wocheKachel({json.dumps({**WOCHE, 'saldo_min': 95, 'tage': [{**TAG, 'frei': True}]})}, 47)", stempel=laeuft(), lauf_min=60)
        self.assertIn("+01:35", text(html))
        self.assertNotIn('id="gz-saldo-kw"', html)


if __name__ == "__main__":
    unittest.main()
