# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sofort-Sync, Nachbesserung: Eine eigene Änderung (Speichern, Kommen) erhöht den Datenstand; die Warte-Route meldet das nach etwa 2 s. Die Seite
zeichnet dafür nicht ein zweites Mal neu und zeigt bei offener Eingabe kein Band „Neuer Stand“; eine Änderung eines anderen Geräts zeichnet weiter neu.
Dazu die Hilfetexte: Nach Kommen, Pause oder Gehen kommt das Neue erst, wenn Rückgängig vorbei ist."""
import unittest

from tests.test_sync_web_1612 import MIT_NODE, funktion, lauf, zeile
from tests.webtext import lesen


class EigeneAenderung(unittest.TestCase):
    """grundlage.js: api() merkt eigene Schreibzugriffe, seiteAktuellHalten wertet den dadurch neuen Stand nicht als neu."""

    def setUp(self):
        """Liest grundlage.js."""
        self.g = lesen("grundlage.js")

    def programm(self, schritte: str) -> dict:
        """api() und seiteAktuellHalten mit erfundenem Server (stand steigt bei jedem erfolgreichen Schreiben); schritte ruft beide auf."""
        konstanten = ("const KOPF_DIENST", "const RUECKGAENGIG_ENDE", "const VORSCHAU_ENDE", "let STAND", "let EIGENE_AENDERUNG_BIS", "const EIGENE_GILT_MS")
        return lauf(*(zeile(self.g, k) for k in konstanten),
                    "const SERVERFEHLER_AB = 500, NICHT_BEREIT_STATUS = 503, VORSCHAU_SPERRE = 'v', KEINE_VERBINDUNG = 'k', KEINE_VERBINDUNG_LADEN = 'k';",
                    "let SCHREIBEN_OFFEN = 0, GELADEN = '', NEUE_VERSION = false, gezeichnet = 0, stand = 5, jetzt = 1000; Date.now = () => jetzt;",
                    "const document = {hidden: false}; globalThis.document = document; const modulAn = () => true, syncSymbol = () => {}, syncKarteAuffrischen = () => {}, syncBald = () => {},"
                    " eingabeGespeichert = () => {}, versatzMerken = () => {}, fehlerMerken = () => {}, uebernommenZeigen = () => { gezeichnet++; return true; };",
                    "const fetch = async (url, o) => { const ok = !url.includes('falsch'); if (o.method !== 'GET' && ok && !url.includes('unveraendert')) stand++;"
                    " return {ok, status: ok ? 200 : 400, headers: {get: () => null}, json: async () => (url.endsWith('/abgleich') ? {stand} : {})}; };",
                    funktion(self.g, "api"), funktion(self.g, "seiteAktuellHalten"),
                    "await seiteAktuellHalten();", schritte,
                    "console.log(JSON.stringify({gezeichnet, STAND, eigene: EIGENE_AENDERUNG_BIS > jetzt}));")

    @MIT_NODE
    def test_eigenes_speichern_zeichnet_nicht_noch_einmal(self):
        r = self.programm("await api('POST', '/stempel', {}); await seiteAktuellHalten();")
        self.assertEqual((r["gezeichnet"], r["STAND"], r["eigene"]), (0, 6, False))

    @MIT_NODE
    def test_aenderung_eines_anderen_geraets_zeichnet_neu(self):
        r = self.programm("stand++; await seiteAktuellHalten();")
        self.assertEqual((r["gezeichnet"], r["STAND"]), (1, 6))

    @MIT_NODE
    def test_nach_der_eigenen_zeichnet_die_naechste_fremde_neu(self):
        r = self.programm("await api('POST', '/tag', {}); await seiteAktuellHalten(); stand++; await seiteAktuellHalten();")
        self.assertEqual((r["gezeichnet"], r["STAND"]), (1, 7))

    @MIT_NODE
    def test_abgelehntes_speichern_verschluckt_keine_fremde_aenderung(self):
        r = self.programm("await api('POST', '/falsch', {}).catch(() => {}); stand++; await seiteAktuellHalten();")
        self.assertEqual(r["gezeichnet"], 1)

    @MIT_NODE
    def test_abgelehnte_eingabe_nach_eigenem_speichern_zeigt_kein_band(self):
        """Design-Lauf 16.12.: Speichern ok, danach eine abgelehnte Eingabe; der Stand vom eigenen Speichern gilt weiter als eigen."""
        r = self.programm("await api('POST', '/tag', {}); await api('POST', '/falsch', {}).catch(() => {}); await seiteAktuellHalten();")
        self.assertEqual((r["gezeichnet"], r["STAND"]), (0, 6))

    @MIT_NODE
    def test_abgelehnte_eingabe_danach_zeichnet_fremde_aenderung(self):
        """Gegenprobe: Nach eigenem Stand und Ablehnung zeichnet eine Änderung eines anderen Geräts neu."""
        r = self.programm("await api('POST', '/tag', {}); await api('POST', '/falsch', {}).catch(() => {}); await seiteAktuellHalten();"
                          " stand++; await seiteAktuellHalten();")
        self.assertEqual((r["gezeichnet"], r["STAND"]), (1, 7))

    @MIT_NODE
    def test_gleichzeitig_abgelehnt_haelt_eigene_nicht_ewig(self):
        """Ablehnung während ein anderes Speichern läuft: kein Band für den eigenen Stand, eine viel spätere fremde Änderung zeichnet neu."""
        r = self.programm("await Promise.all([api('POST', '/tag', {}), api('POST', '/falsch', {}).catch(() => {})]); await seiteAktuellHalten();"
                          " const vorher = gezeichnet; jetzt += 60000; stand++; await seiteAktuellHalten(); gezeichnet = [vorher, gezeichnet];")
        self.assertEqual(r["gezeichnet"], [0, 1])

    @MIT_NODE
    def test_speichern_ohne_neuen_stand_verschluckt_spaeter_nichts(self):
        """Ein Schreibzugriff, der den Datenstand nicht erhöht (nichts geändert): Eine viel spätere Änderung eines anderen Geräts zeichnet neu."""
        r = self.programm("await api('POST', '/unveraendert', {}); await seiteAktuellHalten(); jetzt += 60000; stand++; await seiteAktuellHalten();")
        self.assertEqual(r["gezeichnet"], 1)

    @MIT_NODE
    def test_sync_zaehlt_nicht_als_eigene_aenderung(self):
        """„Jetzt synchronisieren“ übernimmt Einträge anderer Geräte: die müssen gezeichnet werden."""
        r = self.programm("await api('POST', '/abgleich/jetzt', {}); await seiteAktuellHalten();")
        self.assertEqual(r["gezeichnet"], 1)


class HilfeRueckgaengig(unittest.TestCase):
    """Hilfe und Sync-Hinweis versprechen „nach wenigen Sekunden“ nicht für Kommen, Pause und Gehen (Rückgängig hält bis zu 60 s zurück)."""

    def test_hilfe_sync_symbol(self):
        self.assertIn("Nach Kommen, Pause oder Gehen kommt es erst, wenn Rückgängig vorbei ist, höchstens nach 1 Minute", lesen("seiten/hilfe.js"))

    def test_hinweis_web_app(self):
        self.assertIn("nach Kommen, Pause oder Gehen erst, wenn Rückgängig vorbei ist", lesen("darstellung.js"))


if __name__ == "__main__":
    unittest.main()
