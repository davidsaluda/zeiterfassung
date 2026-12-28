# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Querformat kleiner Handys (27.12.2026): das Tag-Blatt lässt genug Platz für die Felder; Chrome gegen einen Wegwerf-Dienst mit erfundenen Tagen."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg_2512_web import MIT_BROWSER  # noqa: E402
from test_gegen_dbg9_2612_web import MitHoehe  # noqa: E402

QUERFORMAT = [(667, 375), (844, 390), (740, 360), (700, 401), (700, 480)]
MIN_FELDER = 190          # sichtbare Höhe für Felder, wenn Kopf und Fuß nicht mitrollen (Ziel dieser Änderung)
TAG_MESSEN = """tagBearbeiten("2026-12-14"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __pause(600);
  const f = document.querySelector("#blatt .blatt-fuss"), k = document.querySelector("#blatt .blatt-kopf"), inh = document.querySelector("#blatt .inh");
  const h = e => Math.round(e.getBoundingClientRect().height), kn = [...f.querySelectorAll("button,.btn")].map(b => { const r = b.getBoundingClientRect(); return {t: Math.round(r.top), h: Math.round(r.height), l: Math.round(r.left), r: Math.round(r.right)}; });
  const spalten = new Set([...document.querySelectorAll("#blatt #e-notiz, #blatt input")].map(e => Math.round(e.getBoundingClientRect().left))).size;
  return {kopf: h(k), fuss: h(f), pos: getComputedStyle(k).position, hoehe: innerHeight, rollweg: inh.scrollHeight - inh.clientHeight, knoepfe: kn,
    frei: innerHeight - (getComputedStyle(k).position === "sticky" ? h(k) + h(f) : 0), spalten};"""


@MIT_BROWSER
class TagBlattQuerformat(MitHoehe):
    """Tag-Blatt im Querformat kleiner Handys."""

    def test_felder_haben_platz_und_knoepfe_stehen_nebeneinander(self):
        """Je Querformat-Größe: mindestens MIN_FELDER px für die Felder, Fußknöpfe in einer Zeile, je mindestens 44 px hoch."""
        for b, h in QUERFORMAT:
            with self.subTest(breite=b, hoehe=h):
                r = self.hoch(TAG_MESSEN, b, h)
                self.assertGreaterEqual(r["frei"], MIN_FELDER, r)
                self.assertEqual(len({k["t"] for k in r["knoepfe"] if k["h"] < 80}), 1, r)
                self.assertTrue(all(k["h"] >= 44 for k in r["knoepfe"]), r)

    def test_hochkant_mit_bildschirmtastatur_rollen_kopf_und_fuss_mit(self):
        """390 x 340 (Tastatur offen, breiter als hoch): kein Querformat, Kopf und Fuß rollen mit, damit die Felder Platz haben."""
        self.assertEqual("static", self.hoch(TAG_MESSEN, 390, 340)["pos"])


if __name__ == "__main__":
    unittest.main()
