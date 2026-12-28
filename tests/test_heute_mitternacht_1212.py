# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund F24 (12.12.2026): „heute“ folgt der Uhr des Geräts, auch wenn die App über Mitternacht offen bleibt.

Vorher wurde `heute` nur beim Laden gesetzt: Heute-Knopf, Übersicht, Stempel-Anzeige und Pausen-Band zeigten nach Mitternacht den Vortag.
Die Tests führen heuteNachziehen (grundlage.js) und den Sekundentakt (anlauf.js) in Node mit Attrappen aus."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_uebersicht_anordnen import MIT_NODE  # noqa: E402
from test_abfragen_0812 import WARTEN, _node  # noqa: E402

GESTERN = "const heute = new Date(Date.now() - 86400000);"     # Stand wie nach dem Laden am Vortag


@MIT_NODE
class HeuteFolgtDerUhr(unittest.TestCase):
    """heuteNachziehen stellt heute auf den neuen Kalendertag und meldet den Wechsel nur einmal."""

    def test_neuer_tag_nach_mitternacht(self):
        r = _node("const heute = new Date(2026, 11, 12, 23, 59, 30);", block(lesen("grundlage.js"), "function heuteNachziehen("),
                  "const a = heuteNachziehen(new Date(2026, 11, 12, 23, 59, 59));",
                  "const b = heuteNachziehen(new Date(2026, 11, 13, 0, 0, 1));",
                  "const c = heuteNachziehen(new Date(2026, 11, 13, 0, 0, 2));",
                  "aus([a, b, c, heute.getDate()]);")
        self.assertEqual(r, [False, True, False, 13])

    def test_jahreswechsel(self):
        r = _node("const heute = new Date(2026, 11, 31, 23, 59);", block(lesen("grundlage.js"), "function heuteNachziehen("),
                  "const w = heuteNachziehen(new Date(2027, 0, 1, 0, 0));",
                  "aus([w, heute.getFullYear(), heute.getMonth() + 1, heute.getDate()]);")
        self.assertEqual(r, [True, 2027, 1, 1])


@MIT_NODE
class SekundentaktZeichnetNeuenTag(unittest.TestCase):
    """Der Sekundentakt (auch ohne laufende Uhr) erkennt den neuen Tag und zeichnet die Seite neu, außer über eine offene Eingabe."""

    def _lauf(self, offen: bool, verborgen: bool = False, netz: bool = True, tippt: bool = False) -> list:
        """Aufrufe von seitenCacheLeeren, stempelAnzeige, GET /konfig, zeigen und navAnpassen (je mit den dann geltenden Regeln) nach drei Takten mit
        heute vom Vortag; verborgen nur im ersten Takt, netz aus: GET /konfig scheitert, tippt: Eingabe beginnt, während die Regeln laden."""
        return _node(GESTERN, "const R = []; let stempelDaten = null, KONFIG = 'alt', offen = " + str(offen).lower() + ";",
                     f"const api = async (m, p) => {{ R.push(m + ' ' + p); offen ||= {str(tippt).lower()}; if (!{str(netz).lower()}) throw new Error('Netz'); return {{werte: 'neu'}}; }};",
                     f"const document = {{hidden: {str(verborgen).lower()}}};",
                     "const seitenCacheLeeren = () => R.push('cache'), zeigen = () => R.push('zeigen ' + KONFIG), navAnpassen = () => R.push('nav ' + KONFIG), eingabeOffen = () => offen;",
                     "const zeitHeuteIso = () => 'heute', zeitNachziehen = () => {}, planBlattNachziehen = () => {};",
                     "const stempelAnzeige = () => R.push('stempel');",
                     "function wanduhr(jetzt = new Date()) { return jetzt; }", block(lesen("grundlage.js"), "function heuteNachziehen("),
                     next(z for z in lesen("grundlage.js").splitlines() if z.startswith("const regelnHolen ")),
                     block(lesen("anlauf.js"), "function tagWechselPruefen("),
                     block(lesen("anlauf.js"), "function sekundenTakt("),
                     "sekundenTakt();", WARTEN, "R.push('|'); document.hidden = false; sekundenTakt(); sekundenTakt();", WARTEN, "aus(R);")

    def test_neu_gezeichnet(self):
        """Erst die Regeln des neuen Tages (eine Regel „ab diesem Datum“ kann heute beginnen), dann die Seite."""
        self.assertEqual(self._lauf(False), ["cache", "stempel", "GET /konfig", "zeigen neu", "|"])

    def test_ohne_netz_trotzdem_gezeichnet(self):
        self.assertEqual(self._lauf(False, netz=False), ["cache", "stempel", "GET /konfig", "zeigen alt", "|"])

    def test_eingabe_waehrend_die_regeln_laden(self):
        """Wer in dieser Zeit zu tippen beginnt, verliert nichts."""
        self.assertEqual(self._lauf(False, tippt=True), ["cache", "stempel", "GET /konfig", "nav neu", "|"])

    def test_nicht_ueber_eingabe(self):
        """Band und Stempel-Taste liegen außerhalb von #inhalt und folgen trotzdem; die Seite nicht."""
        self.assertEqual(self._lauf(True), ["cache", "stempel", "GET /konfig", "nav neu", "|"])

    def test_verborgen_erst_beim_zurueckkommen(self):
        """Verborgen zeichnet nichts und hält den Wechsel zurück; der erste sichtbare Takt holt ihn nach."""
        self.assertEqual(self._lauf(False, verborgen=True), ["|", "cache", "stempel", "GET /konfig", "zeigen neu"])

    def test_zurueck_in_der_app_zuerst_der_tag(self):
        """Zurück aus dem Hintergrund (über Nacht): erst den Tag nachziehen, dann Ampel und Uhr holen (sonst rechnen sie mit dem Vortag)."""
        zeile = next(z for z in lesen("anlauf.js").splitlines() if z.startswith("beimSichtwechsel(") and "quoteAmpelLaufend" in z)
        self.assertLess(zeile.index("tagWechselPruefen()"), zeile.index("quoteAmpelLaufend()"))


if __name__ == "__main__":
    unittest.main()
