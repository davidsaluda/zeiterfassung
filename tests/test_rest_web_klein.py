# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kleine Reste der Oberfläche: toter Titel-Helfer, abgesicherter Konten-Abruf im Tagblatt, Zustand „wartet“ in der Statuszeile der Sync-Seite."""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402
from test_einheitlich_p1 import SYNC_STUBS, grundlage_konstanten, sync_html  # noqa: E402
from test_sync_status import MIT_NODE, letzter, vor  # noqa: E402


class TotenRestEntfernt(unittest.TestCase):
    """Kein toter Titel-Helfer mehr in der Oberfläche."""
    def test_seitenTitel_und_URLAUB_KURZ_weg(self):
        """Die toten Reste seitenTitel und URLAUB_KURZ sind entfernt, auch im Stellvertreter des Hilfe-Tests."""
        js = lesen("app.js")
        self.assertNotIn("seitenTitel", js)
        self.assertNotIn("URLAUB_KURZ", js)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_hilfe.py"), encoding="utf-8") as f:
            self.assertFalse("seitenTitel" in f.read(), "test_hilfe.py stellt noch seitenTitel bereit")


class KontenAbrufAbgesichert(unittest.TestCase):
    """Tagblatt: Abruf der Urlaubskonten."""
    def test_konto_zeigen_faengt_fehler(self):
        """Der Abruf der Urlaubskonten läuft ohne await im Aufrufer: Ein Fehler darf nicht unbehandelt bleiben, sondern kommt als Meldung."""
        k = block(lesen("bausteine/tagblatt.js"), "async function kontoZeigen(")
        self.assertIn("try", k)
        self.assertIn("toastFehler(e.message)", k)


@MIT_NODE
class StatuszeileWartet(unittest.TestCase):
    """Statuszeile der Sync-Seite: Zustand „wartet“ wie die gelbe Wolke."""

    def test_wartet_gelb_mit_wort(self):
        """Automatik an und letzter Lauf vor 20 Minuten: gelb mit dem Wort „Wartet auf den nächsten Sync“."""
        h = sync_html({"plattform": "desktop", "auto": True, "letzter": letzter(20), "alt_tage": 7})
        self.assertIn('class="sync-ampel wartet"', h)
        self.assertIn("Wartet auf den nächsten Sync", h)

    def test_frisch_bleibt_gruen(self):
        """Ein frischer Lauf bleibt grün."""
        self.assertIn('class="sync-ampel ok"', sync_html({"plattform": "desktop", "auto": True, "letzter": letzter(2), "alt_tage": 7}))

    def test_ohne_automatik_nie_wartet(self):
        """Ohne Automatik wartet nichts: Die Ampel bleibt grün."""
        self.assertIn('class="sync-ampel ok"', sync_html({"plattform": "desktop", "auto": False, "letzter": letzter(20), "alt_tage": 7}))

    def test_hilfe_nennt_wartet(self):
        """Die Hilfe zur Sync-Seite erklärt das gelbe Wort der Statuszeile."""
        text = next(z for z in lesen("seiten/hilfe.js").splitlines() if z.strip().startswith("sync: {titel"))
        self.assertIn("Gelb mit „Wartet auf den nächsten Sync“", text)

    def test_fehler_geht_vor_wartet(self):
        """Ein Fehler geht vor „wartet“: rot."""
        self.assertIn('class="sync-ampel rot"', sync_html({"plattform": "desktop", "auto": True, "letzter": letzter(20, ok=False), "alt_tage": 7}))


def ampel_nach(minuten: int, geraete_alt: bool = False) -> list:
    """Zeichnet die Statuszeile grün (Automatik an, gerade synchronisiert), stellt die Uhr um minuten vor und ruft den Minutentakt
    syncStatusLaufend; geraete_alt: beim Zeichnen gemerkter gelber „Stand der Geräte“. Rückgabe: [Klasse der Ampel, Zeichen, Wort]."""
    s = {"auto": True, "plattform": "desktop", "alt_tage": 7, "letzter": {"ok": True, "zeit": vor(0), "geraete": 1, "uebernommen": 0}, "konflikte": [], "geraete_aktiv": 2}
    prog = "\n".join([SYNC_STUBS.replace("const $ =", "let $ ="), *grundlage_konstanten(), lesen("darstellung.js"), f"""
const ZEILE = {{textContent: ""}}, AMPEL = {{className: "sync-ampel ok", textContent: "✓", classList: {{contains: k => AMPEL.className.split(" ").includes(k)}}}}, WORT = {{textContent: "Alles auf dem Stand"}};
$ = q => ({{"#sync-status small": ZEILE, "#sync-status .sync-ampel": AMPEL, "#sync-status b": WORT}})[q] || null;
document.hidden = false; syncStatusStand = {json.dumps(s)}; syncStatusGeraeteAlt = {json.dumps(geraete_alt)};
const echt = Date.now; Date.now = () => echt() + {minuten} * 60000; syncStatusLaufend();
console.log(JSON.stringify([AMPEL.className, AMPEL.textContent, WORT.textContent]));"""])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class MinutentaktFolgtAmpel(unittest.TestCase):
    """Bei offener Sync-Seite wird die Statuszeile mit der Wolke gelb, nicht nur die Zeile „zuletzt …“."""

    def test_nach_16_minuten_wartet(self):
        """Nach 16 Minuten ohne Lauf zeigt die Statuszeile Gelb mit Zeichen und Wort."""
        self.assertEqual(ampel_nach(16), ["sync-ampel wartet", "!", "Wartet auf den nächsten Sync"])

    def test_nach_5_minuten_unveraendert(self):
        """Nach 5 Minuten bleibt die Statuszeile grün."""
        self.assertEqual(ampel_nach(5), ["sync-ampel ok", "✓", "Alles auf dem Stand"])

    def test_gemerkter_stand_der_geraete(self):
        """Der Takt rechnet mit dem beim Zeichnen gemerkten „Stand der Geräte“ (seiten/sync.js erreicht er nicht)."""
        self.assertEqual(ampel_nach(5, geraete_alt=True), ["sync-ampel geraete", "!", "Synchronisiert, aber nicht alle Geräte auf dem Stand"])


if __name__ == "__main__":
    unittest.main()
