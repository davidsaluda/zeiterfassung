# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Nacharbeit aus der Abnahme 30.11.2026 (Oberfläche): Adresse #/suche/<Text> belegt das Suchfeld vor und sucht; Tageszeile (Tag, Woche, Monat)
nennt die Zeitumstellung wie die Exporte, wenn Kommen bis Gehen über die Umstellung reicht (22:00–28:00 in der Herbstnacht)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_eintraege import js_lauf  # noqa: E402
from test_gegen_einheitlich_p2 import MIT_NODE, TAGBLATT, node  # noqa: E402

VON, BIS = "2026-01-01", "2026-12-31"                        # Vorgabe der Suche: das laufende Jahr (heute im Nachbild 26.11.2026)
LEER = {"treffer": [], "anzahl": 0, "mehr": False}


def suche_ueber_adresse(hash_teile: list, text_im_feld: str, aufrufe: int = 1, ueberholt: int = 0) -> dict:
    """seiteSuche aufrufen (wie zeigen() beim Ankommen unter #/hash_teile), danach nachher(); das Formular im Nachbild trägt text_im_feld.
    ueberholt: so oft vorher seiteSuche ohne nachher (zeigen verwirft eine überholte Seite). -> {html der letzten Seite, gesendet: Pfade der Anfragen}."""
    dom = (f'for (const [id, v] of Object.entries({{"s-text": {json.dumps(text_im_feld)}, "s-art": "", "s-von": "{VON}", "s-bis": "{BIS}"}})) '
           'DOM["#" + id] = new El(id, {value: v}); DOM["#s-ergebnis"] = new El("s-ergebnis", {tag: "DIV"});')
    aufruf = (f"(async () => {{ {dom} let html = ''; for (let i = 0; i < {ueberholt}; i++) {{ await seiteSuche(); window.nachher = null; }} for (let i = 0; i < {aufrufe}; i++) {{ html = await seiteSuche(); "
              "const n = window.nachher; window.nachher = null; n && n(); await new Promise(r => setTimeout(r, 0)); } "
              "return {html, gesendet: GESENDET.map(g => g[1])}; })()")
    antworten = {f"GET /suche?text={t}&von={VON}&bis={BIS}": LEER for t in ("Fortbildung+M%C3%BCnchen", "Team")}
    return node("seiten/suche.js", aufruf, antworten, vorher=TAGBLATT + f"\nvar hashTeile = () => {json.dumps(hash_teile)};")


@MIT_NODE
class SucheUeberAdresse(unittest.TestCase):
    """#/suche/<Text> (Kommentar zu fehlerSeite in grundlage.js): Text dekodiert vorbelegen und gleich suchen, Zurück vom Tag sucht nicht neu."""

    def test_text_vorbelegt_und_gesucht(self):
        r = suche_ueber_adresse(["suche", "Fortbildung%20M%C3%BCnchen"], "Fortbildung München")
        self.assertIn('value="Fortbildung München"', r["html"])
        self.assertEqual(r["gesendet"], [f"/suche?text=Fortbildung+M%C3%BCnchen&von={VON}&bis={BIS}"])

    def test_gleiche_adresse_erneut_sucht_nicht_noch_einmal(self):
        r = suche_ueber_adresse(["suche", "Team"], "Team", aufrufe=2)
        self.assertEqual(len(r["gesendet"]), 1)

    def test_ueberholte_seite_verliert_die_suche_nicht(self):
        self.assertEqual(len(suche_ueber_adresse(["suche", "Team"], "Team", ueberholt=1)["gesendet"]), 1)

    def test_ohne_text_keine_suche(self):
        self.assertEqual(suche_ueber_adresse(["suche"], "")["gesendet"], [])

    def test_kaputte_kodierung_ohne_fehler_und_ohne_suche(self):
        r = suche_ueber_adresse(["suche", "%E0%A4%A"], "")
        self.assertEqual(r["gesendet"], [])
        self.assertIn('id="s-text"', r["html"])

    def test_text_wird_maskiert_und_gekuerzt(self):
        r = suche_ueber_adresse(["suche", "%22%3E%3Cimg%20src%3Dx%3E" + "a" * 200], "")
        self.assertNotIn("<img", r["html"])
        wert = r["html"].split('id="s-text"')[1].split('value="')[1].split('"')[0]
        self.assertLessEqual(len(wert.replace("&quot;", '"').replace("&gt;", ">").replace("&lt;", "<")), 100)


ZEITUMSTELLUNG = "Zeitumstellung"
HERBST = {"datum": "2026-10-24", "kommen": "22:00", "gehen": "28:00", "pause": "00:30"}


@MIT_NODE
class TageszeileZeitumstellung(unittest.TestCase):
    """tagInfo (Tag, Woche, Monat): Vermerk wie in CSV, PDF und Nachweis (dokument.zeitumstellung), nur mit zeitumstellung vom Dienst."""

    def info(self, z: dict, einzeln: bool = False) -> str:
        """Liefert die Info-Zeile des Tages aus tagInfo (Node)."""
        return js_lauf(f"console.log(tagInfo({json.dumps(z)}, {json.dumps(einzeln)}))")

    def test_herbstnacht_mit_vermerk(self):
        self.assertEqual(self.info({**HERBST, "zeitumstellung": True}), "Zeitumstellung · 22:00–28:00 · Pause 00:30")   # vorn: am Handy wird die Zeile hinten abgeschnitten

    def test_seite_tag_mit_vermerk(self):
        self.assertIn(ZEITUMSTELLUNG, self.info({**HERBST, "zeitumstellung": True}, True))

    def test_mitternacht_ohne_umstellung_ohne_vermerk(self):
        self.assertNotIn(ZEITUMSTELLUNG, self.info({**HERBST, "datum": "2026-10-09", "gehen": "25:00"}))

    def test_nach_dem_feiertag_vor_zeiten_und_notiz(self):
        z = {**HERBST, "zeitumstellung": True, "notiz": "Nachtschicht", "feiertag": "Tag X"}
        self.assertEqual(self.info(z), "Tag X · Zeitumstellung · 22:00–28:00 · Pause 00:30 · Nachtschicht")


if __name__ == "__main__":
    unittest.main()
