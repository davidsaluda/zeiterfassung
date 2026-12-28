# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Durchgang 8 Web-App, Punkt 1: Solange ein Zeitgeber der Staffel (1/5/15 min) wartet, stößt eine Änderung keinen weiteren automatischen Sync an;
die Änderung geht mit dem Staffelversuch hinaus. Von Hand, vor dem Verbergen, bei Rückkehr, Takt und Netz bleiben unberührt. Läuft in Node mit Attrappen."""
import json
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen, block  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ZEITGEBER = ("let ZEITGEBER = [], LAUF = [], GELOESCHT = [];\n"
             "function setTimeout(f, ms) { ZEITGEBER.push(ms); LAUF.push(f); return ZEITGEBER.length; }\n"
             "function clearTimeout(id) { if (id) GELOESCHT.push(id); }\n")


def staffel(programm: str):
    """Führt wiederholer aus grundlage.js mit Zeitgeber-Attrappen aus; programm gibt JSON aus."""
    return node_json(ZEITGEBER + block(lesen("grundlage.js"), "function wiederholer(") + "\n" + programm)


def nach_aenderung(wartet: bool, verborgen=False, rueck=None, netz=True, laeuft=False, ausstehend=False, ende=False) -> dict:
    """syncNachAenderung mit einer Staffel, die wartet oder nicht, und einem laufenden Sync oder nicht.
    ende: der Sync kommt danach zurück (finally läuft). Liefert die Aufrufe und AUSSTEHEND."""
    js = lesen("grundlage.js")
    texte = []
    for name in ("syncNachAenderung", "githubAutomatisch"):
        start = js.index(f"function {name}(")
        texte.append(js[start:js.index("\n}", start) + 2])
    return node_json(f"const aufrufe = []; let BALD = 9, rueckId = {json.dumps(rueck)}, KEINE_ABLAGE = {json.dumps(not netz)}, AUSSTEHEND = {json.dumps(ausstehend)}, GITHUB_AUTO = {'Promise.resolve()' if laeuft else 'null'};\n"
                     "const githubSync = async (m, v) => { aufrufe.push(['github', m, v]); }; const netzSync = () => aufrufe.push(['netz']); const syncBald = () => aufrufe.push(['bald']);\n"
                     f"const githubNochmal = Object.assign(() => {{}}, {{wartet: () => {json.dumps(wartet)}}});\n"
                     + "\n".join(texte) + f"\nsyncNachAenderung({json.dumps(verborgen)}); const pause = () => new Promise(ok => setTimeout(ok, 5));"
                     f"\npause().then(() => console.log(JSON.stringify({{aufrufe, AUSSTEHEND, laeuft: GITHUB_AUTO !== null}})));")


@MIT_NODE
class StaffelWartet(unittest.TestCase):
    """wiederholer meldet nach außen, ob ein Zeitgeber der Staffel wartet."""

    def test_wartet_nach_fehlschlag_nicht_vorher(self):
        self.assertEqual(staffel("const w = wiederholer(() => {}); const a = w.wartet(); w(true, [60]); console.log(JSON.stringify([a, w.wartet()]));"), [False, True])

    def test_wartet_nicht_mehr_nach_ablauf_des_zeitgebers(self):
        self.assertEqual(staffel("const w = wiederholer(() => {}); w(true, [60]); LAUF[0](); console.log(JSON.stringify(w.wartet()));"), False)

    def test_wartet_nicht_nach_erfolg(self):
        self.assertEqual(staffel("const w = wiederholer(() => {}); w(true, [60]); w(false, [60]); console.log(JSON.stringify(w.wartet()));"), False)

    def test_wartet_nicht_nach_dem_ende_der_staffel(self):
        """Nach dem letzten Versuch wartet kein Zeitgeber mehr: weitere Änderungen gehen wieder selbst hinaus."""
        self.assertEqual(staffel("const w = wiederholer(() => {}); w(true, [60]); LAUF[0](); w(true, [60]); console.log(JSON.stringify(w.wartet()));"), False)

    def test_wartet_bei_leerer_staffel_nie(self):
        self.assertEqual(staffel("const w = wiederholer(() => {}); w(true, []); console.log(JSON.stringify(w.wartet()));"), False)


@MIT_NODE
class AenderungWartetAufStaffel(unittest.TestCase):
    """syncNachAenderung überspringt nur den GitHub-Sync, solange die Staffel wartet oder ein Sync nach einer Änderung läuft."""

    def test_staffel_wartet_kein_github_sync(self):
        r = nach_aenderung(True)
        self.assertEqual((r["aufrufe"], r["AUSSTEHEND"]), ([["netz"]], True))

    def test_ohne_wartende_staffel_geht_es_hinaus(self):
        r = nach_aenderung(False)
        self.assertEqual((r["aufrufe"], r["AUSSTEHEND"]), ([["github", False, False], ["netz"]], False))

    def test_vor_dem_verbergen_geht_es_trotz_staffel_sofort_hinaus(self):
        self.assertEqual(nach_aenderung(True, verborgen=True)["aufrufe"], [["github", False, True], ["netz"]])

    def test_offenes_rueckgaengig_plant_neu(self):
        self.assertEqual(nach_aenderung(True, rueck="r1")["aufrufe"], [["bald"]])

    def test_laufender_sync_stoesst_keinen_zweiten_an(self):
        """Antwortet GitHub 15 s lang nicht, hielte ein zweiter Sync den Rechenkern noch einmal 15 s auf."""
        r = nach_aenderung(False, laeuft=True)
        self.assertEqual((r["aufrufe"], r["AUSSTEHEND"]), ([["netz"]], True))

    def test_ohne_laufenden_sync_geht_es_hinaus_und_der_zeiger_wird_geloescht(self):
        """Läuft kein Sync, geht die Änderung sofort hinaus; nach dessen Ende ist der Zeiger gelöscht."""
        r = nach_aenderung(False, ausstehend=False)
        self.assertEqual(r["aufrufe"], [["github", False, False], ["netz"]])
        self.assertFalse(r["laeuft"], "der Zeiger wird nach dem Ende gelöscht")

    def test_verpasste_aenderung_nach_ende_ohne_staffel_plant_neuen_sync(self):
        js = lesen("grundlage.js")
        start = js.index("function githubAutomatisch(")
        text = js[start:js.index("\n}", start) + 2]
        for wartet, ausstehend, erwartet in ((False, True, ["github", "bald"]), (False, False, ["github"]), (True, True, ["github"])):
            with self.subTest(wartet=wartet, ausstehend=ausstehend):
                r = node_json("const aufrufe = []; let GITHUB_AUTO = null, AUSSTEHEND = " + json.dumps(ausstehend) + ";\n"
                              "const githubSync = async () => { aufrufe.push('github'); }; const syncBald = () => aufrufe.push('bald');\n"
                              f"const githubNochmal = {{wartet: () => {json.dumps(wartet)}}};\n{text}\n"
                              "githubAutomatisch(false); setTimeout(() => console.log(JSON.stringify(aufrufe)), 5);")
                self.assertEqual(r, erwartet)

    def test_erfolgreicher_sync_loescht_ausstehend_ein_fehlschlag_nicht(self):
        """Trug der Sync die Änderung (Rückgabe true), kommt kein überflüssiger zweiter; ein Fehlschlag lässt sie ausstehend."""
        js = lesen("grundlage.js")
        start = js.index("function githubAutomatisch(")
        text = js[start:js.index("\n}", start) + 2]
        for ergebnis, erwartet in ((True, (["github"], False)), (False, (["github", "bald"], True))):
            with self.subTest(ergebnis=ergebnis):
                r = node_json("const aufrufe = []; let GITHUB_AUTO = null, AUSSTEHEND = true;\n"
                              f"const githubSync = async () => {{ aufrufe.push('github'); return {json.dumps(ergebnis)}; }}; const syncBald = () => aufrufe.push('bald');\n"
                              f"const githubNochmal = {{wartet: () => false}};\n{text}\n"
                              "githubAutomatisch(false); setTimeout(() => console.log(JSON.stringify([aufrufe, AUSSTEHEND])), 5);")
                self.assertEqual(tuple(r), erwartet)

    def test_ende_des_ersten_syncs_loescht_zeiger_des_zweiten_nicht(self):
        """Startet ein Takt einen zweiten Sync, während der erste läuft, gilt nach dem Ende des ersten der zweite weiter als laufend."""
        js = lesen("grundlage.js")
        start = js.index("function githubAutomatisch(")
        text = js[start:js.index("\n}", start) + 2]
        r = node_json("let GITHUB_AUTO = null, AUSSTEHEND = false; const aufloesen = [];\n"
                      "const githubSync = () => new Promise(res => aufloesen.push(res)); const syncBald = () => {};\n"
                      f"const githubNochmal = {{wartet: () => false}};\n{text}\n"
                      "githubAutomatisch(false); githubAutomatisch(false); aufloesen[0]();\n"
                      "setTimeout(() => console.log(JSON.stringify(GITHUB_AUTO !== null)), 5);")
        self.assertTrue(r)


if __name__ == "__main__":
    unittest.main()
