# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Neue Version der Web-App ohne Server, während noch Anfragen der alten Seite laufen (Fund 27.12.2026, Update-Test unter Last): Das alte Dienst-Skript wartete bis zu
120 s auf Antworten einer Seite, die es nach dem Neuladen nicht mehr gibt; so lange blieb die Seite leer, weil das neue erst danach übernehmen darf."""
import os
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import test_gegen_dbg5_2612_webapp as dbg5  # noqa: E402

FALL = "update_anfrage"
START_HOECHSTENS_MS = 60000                    # weit unter den 120 s des Dienst-Skripts, weit über dem Start unter Last (rund 6 s, unter Volllast rund 30 s)
LAUF = r"""
async function updateAnfrageFall() {
  const a = await updateVorbereiten();
  await oeffnen();
  if (await gesteuert() === null) throw new Error("Folgestart: kein Dienst-Skript");
  WEB = WEB_B;
  await js(`versionJetzt()`);
  const bereit = await bis(() => js("NEUE_VERSION === true"), 60000);
  // Der Rechenkern arbeitet der Reihe nach: Ab der zweiten Anfrage meldet die Seite „wartet“, das alte Dienst-Skript wartet dann bis zu 120 s. Dann lädt die Seite neu.
  await js(`window.__alt = true; for (let j = 2018; j < 2027; j++) fetch("api/jahr/" + j).catch(() => {}); setTimeout(() => location.reload(), 60); 1`);
  const t0 = Date.now();
  await bis(async () => (await version()) !== a.versionA && await js(UEBERSICHT), 150000);
  return {bereit, ms: Date.now() - t0, versionB: await version(), tage: await tageLesen()};
}
"""


@unittest.skipIf(dbg5.GRUND, dbg5.GRUND)
class UpdateMitLaufenderAnfrage(unittest.TestCase):
    """Die neue Version startet zügig, auch wenn beim Neuladen noch Anfragen offen waren."""

    def test_neue_version_startet_trotz_offener_anfragen(self):
        """Neun Anfragen offen, dann Neuladen mit wartender neuer Version: in weniger als 60 s läuft die neue mit allen Daten."""
        ordner = tempfile.mkdtemp(prefix="pruef-update-")
        self.addCleanup(shutil.rmtree, ordner, True)
        web, web_b = dbg5._bauen_zwei(ordner)
        treiber = os.path.join(ordner, "treiber.mjs")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(dbg5._treiber().replace(dbg5.ANFANG, LAUF + dbg5.ANFANG + f"\n  {FALL}: () => updateAnfrageFall(),", 1))
        e = dbg5._lauf_zwei(treiber, web, web_b, FALL)
        self.assertNotIn("fehler", e, e)
        self.assertIsNotNone(e["bereit"], e)
        self.assertEqual((e["versionB"], e["tage"]), (dbg5.VERSION_B, ["2027-02-01"]), e)
        self.assertLess(e["ms"], START_HOECHSTENS_MS, e)


if __name__ == "__main__":
    unittest.main()
