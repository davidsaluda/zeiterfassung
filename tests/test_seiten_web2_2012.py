# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Seiten der Web-Oberfläche (Durchgang 2, Team web2): Zustände nach Fehlern."""
import re
import shutil
import unittest

MELDUNG_ZEILEN = r"const (meldung|festText|ZAHL_VOR_PROZENT|ZAHL_VOR_EINHEIT|WERTPAAR|SPANNE|ORDNUNGSZAHL|STUNDEN_GRENZE) = "   # echte meldung samt festText


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FamilientageSchalterFehler(unittest.TestCase):
    """Lehnt der Dienst „Familientage nutzen“ ab, springt der Schalter zurück und die Meldung steht da (wie bei den Updates)."""

    def test_schalter_springt_bei_fehler_zurueck(self):
        """Der Haken wurde gesetzt, der Dienst antwortet mit Fehler: Haken wieder aus, Meldung sichtbar."""
        from tests.testhilfen import node_json
        from tests.webtext import block, lesen
        js = lesen("seiten/urlaub.js")
        echte_meldung = [z for z in lesen("darstellung.js").splitlines() if re.match(MELDUNG_ZEILEN, z) or z.startswith("const fehlerKastenDa")]
        prog = r"""
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const jahr = 2026, haken = {checked: true}, fehlerBox = {innerHTML: "", closest: () => null};
const $ = s => s === "#fam-fehler" ? fehlerBox : s === "[data-wechsel=familientageSchalten]" ? haken : null;
const api = async () => { throw new Error("Nicht erreichbar."); }, zeigen = () => {};
""" + "\n".join(echte_meldung + [block(lesen("darstellung.js"), "function kastenFehler("), block(js, "async function familientageSchalten(")]) + """
(async () => { await familientageSchalten(true); console.log(JSON.stringify({an: haken.checked, box: fehlerBox.innerHTML})); })();"""
        erg = node_json(prog)
        self.assertFalse(erg["an"])
        self.assertIn("Nicht erreichbar.", erg["box"])


if __name__ == "__main__":
    unittest.main()
