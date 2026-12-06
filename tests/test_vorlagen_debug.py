# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team Vorlagen: Arbeitszeit-Vorlagen setzen nur Wochenstunden und Arbeitstage, nie Dienstverhältnis oder Kind krank
(Entscheidung des Entwicklers). „Beamte Bayern“ ist keine Stunden-Vorlage mehr; das Dienstverhältnis wählt die Person daneben selbst,
beim ersten Start im Schritt „Wie viel arbeitest du?“ (ab Werk Angestellte), unter Einstellungen in seiner Karte.

Server läuft je Test in einer Wegwerf-Datenbank; die Oberfläche läuft in Node mit erfundenen Antworten."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
import test_api as _api  # noqa: E402  (nur call/js)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402
from test_ui_daten_start import PROFILE, VORHER_EINRICHTUNG  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
VORLAGEN_NAMEN = ["Vollzeit 40 Std.", "Vollzeit 40,5 Std.", "Teilzeit 30 Std.", "Teilzeit 20 Std."]
BEAMTE_BY = {"dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "beamte_by"}


class NurStundenUndTage(unittest.TestCase):
    """Die Vorlagen kennen nur Wochenstunden und Arbeitstage."""

    def test_vier_vorlagen_ohne_beamte(self):
        self.assertEqual(list(konfig.VORLAGEN), VORLAGEN_NAMEN)

    def test_nur_stunden_und_tage(self):
        for name, werte in konfig.VORLAGEN.items():
            self.assertEqual(set(werte), {"wochenstunden", "arbeitstage"}, name)


class VorlageLaesstDienstStehen(unittest.TestCase):
    """Route: nach „Beamte Bayern“ (Dienstverhältnis, Kind krank) eine Vorlage speichern ändert Frist, Ansparen und Kind krank nicht."""

    def setUp(self):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Hält den Server an, schließt ihn und setzt die Einstellungen zurück."""
        self.httpd.shutdown()
        self.httpd.server_close()
        server.konfig.zuruecksetzen()

    call, js = _api.T.call, _api.T.js

    def speichern(self, werte):
        """Speichert die Einstellungen rückwirkend über die API und liefert die gespeicherten Werte."""
        s, r = self.js("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": werte})
        self.assertEqual(s, 200, r)
        return r["werte"]

    def test_teilzeit_nach_beamten_bayern(self):
        self.speichern(BEAMTE_BY)
        w = self.speichern(konfig.VORLAGEN["Teilzeit 30 Std."])
        self.assertEqual((w["dienstverhaeltnis"], w["kind_krank_dienst"], w["wochenstunden"]), ("beamte_by", "beamte_by", 30.0))
        self.assertEqual(konfig.kind_krank_grenze(w, 2026), 12)
        self.assertEqual(bericht._frist_regel(self.db, 2027), (date(2027, 6, 30), True, True))     # Frist 30.06., Ansparen, Verfall sicher

    def test_eigene_frist_bleibt(self):
        self.speichern({"dienstverhaeltnis": "eigen", "resturlaub_frist": "09-30", "resturlaub_ansparen": True})
        w = self.speichern(konfig.VORLAGEN["Vollzeit 40,5 Std."])
        self.assertEqual((w["dienstverhaeltnis"], w["resturlaub_frist"], w["resturlaub_ansparen"]), ("eigen", "09-30", True))

    def test_eigene_frist_ohne_tag_gilt_31_03(self):
        """Erster Start mit „Eigene Frist“ sendet nur das Dienstverhältnis: Frist ab Werk 31.03., kein Ansparen."""
        w = self.speichern({**konfig.VORLAGEN["Teilzeit 20 Std."], "dienstverhaeltnis": "eigen"})
        self.assertEqual((w["resturlaub_frist"], w["resturlaub_ansparen"]), ("03-31", False))


@MIT_NODE
class ErsterStartMitDienstverhaeltnis(unittest.TestCase):
    """Schritt 3: Vorlage für Stunden und Tage, daneben die Wahl des Dienstverhältnisses (ab Werk Angestellte); „Fertig“ sendet beides."""

    STUMMEL = (VORHER_EINRICHTUNG + "einrichtungZeichnen = () => {}; einrichtungMerken = () => {}; const toast = () => {};"
               "darstellung = () => {}; einrichtungEnde = async () => {}; rundgangAngebot = () => {};")
    ANTWORT = {"PUT /konfig": {"werte": {}}, "PUT /einrichtung": {"ok": True}}

    def karte(self, werte):
        """Liefert das HTML der Einrichtungs-Karte im Schritt 3 mit den Werten."""
        return node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 3, pr: {json.dumps(PROFILE)}, werte: {json.dumps(werte)}}}, einrichtungKarte())",
                    vorher=VORHER_EINRICHTUNG)

    def test_schritt_3_vier_vorlagen_und_dienst(self):
        html = self.karte({})
        self.assertEqual(html.count('data-klick="einrichtungVorlage"'), len(VORLAGEN_NAMEN))
        self.assertNotIn(">Beamte Bayern</button>", html)
        self.assertIn('<label for="ei-dv">', html)
        self.assertIn('<option value="angestellt" selected>', html)
        for wert in konfig.DIENSTVERHAELTNISSE:
            self.assertIn(f'<option value="{wert}"', html)

    def test_gewaehlter_dienst_bleibt_ausgewaehlt(self):
        self.assertIn('<option value="beamte_by" selected>', self.karte({"dienstverhaeltnis": "beamte_by"}))

    def test_teilzeit_30_und_beamte_bayern(self):
        werte = node("seiten/start.js", "(EINRICHTUNG = {schritt: 3, pr: null, werte: {dienstverhaeltnis: 'beamte_by'}}, einrichtungVorlage('Teilzeit 30 Std.'), "
                     "einrichtungFertig()).then(() => GESENDET[0][2].werte)", api=self.ANTWORT, vorher=self.STUMMEL)
        self.assertEqual(werte, {"dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "beamte_by", **konfig.VORLAGEN["Teilzeit 30 Std."]})   # Kind krank gleich mit

    def test_merken_liest_den_dienst(self):
        self.assertIn('"#ei-dv"', block(lesen("seiten/start.js"), "function einrichtungMerken("))


class EinstellungenOhneDienst(unittest.TestCase):
    """Einstellungen: die Vorlage fasst Dienstverhältnis und Kind krank nicht an."""

    def test_regelnvorlage_ohne_dienst_und_kind_krank(self):
        rumpf = block(lesen("seiten/einstellungen_arbeitszeit.js"), "function regelnVorlage(")
        for feld in ('"#dv-wahl"', '"#kk-dienst"', "kindKrankWahl", "dienstEigenWahl"):
            self.assertNotIn(feld, rumpf)

    def test_oberflaeche_spiegelt_den_dienst(self):
        self.assertEqual(json.loads(lesen("grundlage.js").split("const VORLAGEN = ")[1].split(";")[0]), konfig.VORLAGEN)


if __name__ == "__main__":
    unittest.main()
