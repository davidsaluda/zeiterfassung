# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, Team Einrichtung (unabhängig vom Team geschrieben): Arbeitszeit-Vorlagen über die echte Route
mit Grenzfällen (Schaltjahr, Feiertag, Jahreswechsel, Teilzeit-Abschnitt ab Datum), Sicherheit der Route, Vorlage bis „Fertig“
im ersten Start, Eintragen unter Einstellungen und das Umzug-Blatt in jeder Fassung.

Server läuft je Test in einer Wegwerf-Datenbank; die Oberfläche läuft in Node mit erfundenen Antworten."""
import json
from datetime import date
import os
import shutil
import sys
import tempfile
import threading
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
import test_api as _api  # noqa: E402  (nur call/js, die Klassen dort nicht hier einsammeln)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402
from test_ui_daten_start import PROFILE, VORHER_EINRICHTUNG  # noqa: E402
from daten import konfig  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
JSON_KOPF = {"Content-Type": "application/json"}


class VorlagenUeberDieRoute(unittest.TestCase):
    """PUT /api/konfig mit den Werten einer Vorlage, wie „Fertig“ beim ersten Start und die Speichern-Knöpfe sie senden."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank auf einem freien Port."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Stoppt den Server und setzt die Voreinstellungen zurück."""
        self.httpd.shutdown()
        self.httpd.server_close()
        server.konfig.zuruecksetzen()

    call, js = _api.T.call, _api.T.js

    def roh(self, methode, pfad, daten, kopf):
        """Anfrage mit eigenen Köpfen; gibt Status und Text der Antwort."""
        import urllib.error
        import urllib.request
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", method=methode, data=json.dumps(daten).encode(), headers=kopf)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode()

    def vorlage(self, name, modus="rueckwirkend", werte_dazu=None, **mehr):
        """Speichert die Werte der Vorlage über PUT /api/konfig, prüft Status 200 und liefert die Antwort."""
        s, r = self.js("PUT", "/api/konfig", {"modus": modus, "werte": {**konfig.VORLAGEN[name], **(werte_dazu or {})}, **mehr})
        self.assertEqual(s, 200, r)
        return r

    def tag(self, iso):
        """Liefert den Tag zum ISO-Datum aus GET /api/monat."""
        jahr, monat, t = map(int, iso.split("-"))
        return self.js("GET", f"/api/monat/{jahr}/{monat}")[1]["tage"][t - 1]

    def test_jede_vorlage_wird_gespeichert_und_laesst_homeoffice_stehen(self):
        vorher = self.js("GET", "/api/konfig")[1]["werte"]
        for name, werte in konfig.VORLAGEN.items():
            neu = self.vorlage(name)["werte"]
            self.assertEqual({k: neu[k] for k in werte}, werte, name)
            self.assertEqual((neu["ho_modus"], neu["ho_grenze"], neu["module_aus"]), (vorher["ho_modus"], vorher["ho_grenze"], vorher["module_aus"]), name)

    def test_teilzeit_20_im_schaltjahr_29_februar_vier_stunden(self):
        self.vorlage("Teilzeit 20 Std.")
        self.db.tag_setzen(date(2024, 1, 1), 0, 0, "", "Beginn")  # Gleitzeit-Konto beginnt hier, sonst zählt 2024 kein Soll (woche.konto_beginn)
        tag = self.tag("2024-02-29")                                                      # Donnerstag, kein Sondertag
        self.assertEqual((tag["feiertag"], tag["soll_konto_min"]), ("", 240))

    def test_vollzeit_40_im_schaltjahr_29_februar_acht_stunden(self):
        self.vorlage("Vollzeit 40 Std.")
        self.db.tag_setzen(date(2024, 1, 1), 0, 0, "", "Beginn")  # Gleitzeit-Konto beginnt hier, sonst zählt 2024 kein Soll (woche.konto_beginn)
        self.assertEqual(self.tag("2024-02-29")["soll_konto_min"], 480)

    def test_faschingsdienstag_am_schalttag_bleibt_bei_seinen_stunden(self):
        """29.02.2028 ist Faschingsdienstag: Soll nach fasching_std (ab Werk 4 Std.), die Vorlage ändert das nicht."""
        self.vorlage("Vollzeit 40 Std.")
        tag = self.tag("2028-02-29")
        self.assertIn("Faschingsdienstag", tag["feiertag"])
        self.assertEqual(tag["soll_konto_min"], 240)

    def test_vollzeit_40_5_minutengenau_je_tag(self):
        self.vorlage("Vollzeit 40,5 Std.")
        self.assertEqual(self.tag("2028-03-01")["soll_konto_min"], 486)                  # 40,5 h / 5 Tage = 8:06, kein Runden

    def test_vollzeit_40_5_schalttag_fasching_feiertag(self):
        self.vorlage("Vollzeit 40,5 Std.")
        self.db.tag_setzen(date(2024, 1, 1), 0, 0, "", "Beginn")  # Gleitzeit-Konto beginnt hier, sonst zählt 2024 kein Soll (woche.konto_beginn)
        self.assertEqual(self.tag("2024-02-29")["soll_konto_min"], 486)                  # Schalttag, Donnerstag
        self.assertEqual(self.tag("2028-02-29")["soll_konto_min"], 240)                  # Faschingsdienstag am Schalttag: fasching_std
        self.assertEqual(self.tag("2028-05-01")["soll_konto_min"], 0)                    # Tag der Arbeit

    def test_feiertag_hat_kein_soll(self):
        self.vorlage("Teilzeit 30 Std.")
        tag = self.tag("2028-05-01")                                                      # Montag, Tag der Arbeit
        self.assertEqual(tag["soll_konto_min"], 0, tag)

    def test_jahreswechsel_silvester_frei_neujahr_feiertag(self):
        self.vorlage("Teilzeit 20 Std.")
        self.assertEqual(self.tag("2027-12-31")["soll_konto_min"], 0)                     # Freitag, Silvester frei ab Werk
        self.assertEqual(self.tag("2028-01-03")["soll_konto_min"], 240)                   # erster Montag im neuen Jahr

    def test_wochenende_ohne_soll(self):
        self.vorlage("Vollzeit 40 Std.")
        self.assertEqual(self.tag("2028-03-04")["soll_konto_min"], 0)                     # Samstag

    def test_teilzeit_ab_datum_laesst_tage_davor_in_ruhe(self):
        """Wechsel in Teilzeit (z. B. nach der Elternzeit) ab 1.1.2028: der Dezember davor bleibt bei Vollzeit."""
        self.vorlage("Vollzeit 40 Std.")
        self.vorlage("Teilzeit 20 Std.", modus="ab_datum_folgend", ab="2028-01-01")
        self.assertEqual(self.tag("2027-12-29")["soll_konto_min"], 480)
        self.assertEqual(self.tag("2028-01-04")["soll_konto_min"], 240)

    def test_nach_beamten_bleibt_beamte(self):
        """Debugging 29.11.2026, vorlagen: Die Vorlage ändert das selbst gewählte Dienstverhältnis nicht (vorher wieder angestellt)."""
        self.vorlage("Vollzeit 40 Std.", werte_dazu={"dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "beamte_by"})
        w = self.vorlage("Teilzeit 30 Std.")["werte"]
        self.assertEqual((w["dienstverhaeltnis"], w["kind_krank_dienst"]), ("beamte_by", "beamte_by"))
        self.assertEqual(konfig.kind_krank_grenze(w, 2026), 12)

    def test_ohne_json_kopf_abgelehnt(self):
        s, _ = self.roh("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": konfig.VORLAGEN["Teilzeit 20 Std."]}, {"Content-Type": "text/plain"})
        self.assertIn(s, (403, 415))                                                     # wie test_sicherheit
        self.assertNotEqual(self.js("GET", "/api/konfig")[1]["werte"]["wochenstunden"], 20.0)

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({**JSON_KOPF, "Origin": "https://boese.example"}, {**JSON_KOPF, "Sec-Fetch-Site": "cross-site"}):
            s, _ = self.roh("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {**konfig.VORLAGEN["Vollzeit 40 Std."], "dienstverhaeltnis": "beamte_by"}}, kopf)
            self.assertEqual(s, 403, kopf)
        self.assertNotEqual(self.js("GET", "/api/konfig")[1]["werte"]["dienstverhaeltnis"], "beamte_by")

    def test_grenzen_und_fehler_ohne_echo(self):
        boese = "<script>x</script>"
        for werte in ({**konfig.VORLAGEN["Teilzeit 20 Std."], "wochenstunden": -1}, {**konfig.VORLAGEN["Teilzeit 20 Std."], "wochenstunden": 1000},
                      {**konfig.VORLAGEN["Vollzeit 40 Std."], "dienstverhaeltnis": boese}, {**konfig.VORLAGEN["Vollzeit 40 Std."], "kind_krank_dienst": boese}):
            s, text = self.roh("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": werte}, JSON_KOPF)
            self.assertEqual(s, 400, werte)
            self.assertNotIn("<script>", text)
            self.assertNotIn("Traceback", text)

    def test_null_stunden_nach_vorlage(self):
        """0 Wochenstunden nach einer Vorlage: abgelehnt (Grenze 1 bis 60), die Vorlage bleibt stehen, der Tag rechnet mit 4 Std. weiter."""
        self.vorlage("Teilzeit 20 Std.")
        s, r = self.js("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {**konfig.VORLAGEN["Teilzeit 20 Std."], "wochenstunden": 0}})
        self.assertEqual((s, r["fehler"].startswith("Wochenstunden")), (400, True), r)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["wochenstunden"], 20.0)
        self.assertEqual(self.tag("2028-03-01")["soll_konto_min"], 240)


@MIT_NODE
class VorlageBisFertig(unittest.TestCase):
    """Erster Start: Vorlage in Schritt 3, dann „Fertig“ sendet genau ihre Werte (rückwirkend), weitere Eingaben bleiben."""

    STUMMEL = (VORHER_EINRICHTUNG + "einrichtungZeichnen = () => {}; einrichtungMerken = () => {}; const toast = () => {};"
               "darstellung = () => {}; einrichtungEnde = async () => {}; rundgangAngebot = () => {};")
    ANTWORT = {"PUT /konfig": {"werte": {}}, "PUT /einrichtung": {"ok": True}}

    def fertig(self, werte_vorher, *vorlagen):
        """Wählt in Schritt 3 die Vorlagen, drückt „Fertig“ und liefert, was gesendet wurde."""
        wahl = "".join(f"einrichtungVorlage({json.dumps(n)}), " for n in vorlagen)
        return node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 3, pr: null, werte: {json.dumps(werte_vorher)}}}, {wahl}einrichtungFertig())"
                    ".then(() => GESENDET)", api=self.ANTWORT, vorher=self.STUMMEL)

    def test_fertig_sendet_die_vorlage_rueckwirkend(self):
        gesendet = self.fertig({}, "Teilzeit 20 Std.")
        self.assertEqual(gesendet[0], ["PUT", "/konfig", {"werte": konfig.VORLAGEN["Teilzeit 20 Std."], "modus": "rueckwirkend"}])
        self.assertEqual(gesendet[1], ["PUT", "/einrichtung", {"stand": "fertig", "seit": "heute"}])        # ohne Wahl in Schritt 6: ab heute (U5)

    def test_bundesland_und_grenze_bleiben(self):
        werte = self.fertig({"bundesland": "BE", "ho_grenze": 40, "dienstverhaeltnis": "beamte_by"}, "Vollzeit 40,5 Std.")[0][2]["werte"]
        self.assertEqual(werte, {"bundesland": "BE", "ho_grenze": 40, "dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "beamte_by",
                                 **konfig.VORLAGEN["Vollzeit 40,5 Std."]})   # Beamte Bayern beim ersten Start stellt Kind krank mit um

    def test_letzte_vorlage_gewinnt(self):
        werte = self.fertig({"wochenstunden": 25}, "Vollzeit 40,5 Std.", "Teilzeit 20 Std.", "Teilzeit 30 Std.")[0][2]["werte"]
        self.assertEqual(werte, konfig.VORLAGEN["Teilzeit 30 Std."])

    def test_schritt_3_zeigt_die_werte_der_vorlage(self):
        html = node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 3, pr: null, werte: {json.dumps(konfig.VORLAGEN['Teilzeit 20 Std.'])}}}, einrichtungKarte())",
                    vorher=VORHER_EINRICHTUNG)
        self.assertIn('id="ei-ws" type="number" value="20"', html)
        for t in ("Mo", "Di", "Mi", "Do", "Fr"):
            self.assertIn(f'value="{t}" checked', html)
        self.assertNotIn('value="Sa" checked', html)

    def test_schritt_1_nach_wahl_hat_weiter_und_zurueck(self):
        html = node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 1, pr: {json.dumps({**PROFILE, 'gewaehlt': 'Nur Zeiterfassung'})}, werte: {{}}}}, einrichtungKarte())",
                    vorher=VORHER_EINRICHTUNG)
        for knopf in ("einrichtungWeiter", "einrichtungZurueck", "einrichtungUeberspringen"):
            self.assertIn(f'data-klick="{knopf}"', html)
        self.assertNotIn('aria-pressed="true" disabled', html)                        # das gewählte bleibt klickbar (führt weiter)


@MIT_NODE
class VorlageInDenEinstellungen(unittest.TestCase):
    """regelnVorlage trägt Stunden und Tage ein (mit kleinem Ersatz-DOM), schickt nichts und lässt Dienstverhältnis und Kind krank stehen."""

    def eintragen(self, name):
        """Trägt die Vorlage über regelnVorlage in ein Ersatz-DOM ein und liefert die Felder und die gewählten Tage."""
        dom = ("const FELDER = {'#r-ws': {value: '40'}, '#dv-wahl': {value: 'eigen'}, '#kk-dienst': {value: 'eigen'}, '#kk-max': {value: '3'},"
               " '#dv-eigen': {style: {}}}; const TAGE = ['Mo','Di','Mi','Do','Fr','Sa','So'].map(v => ({value: v, checked: v === 'Sa'}));"
               "globalThis.document = {querySelector: s => FELDER[s], querySelectorAll: s => s === '#r-tage input' ? TAGE : []};"
               "$ = s => FELDER[s]; feiertagDaten ={u: {kind_krank_vorgaben: {gesetzlich: 15, beamte_by: 12}}};"
               "kindKrankSatz = () => {}; toast = () => {};")
        return node("seiten/einstellungen_arbeitszeit.js", f"(regelnVorlage({json.dumps(name)}), [FELDER, TAGE.filter(t => t.checked).map(t => t.value), GESENDET])",
                    vorher=dom)

    def test_vollzeit_40_5_traegt_ein_ohne_zu_speichern(self):
        felder, tage, gesendet = self.eintragen("Vollzeit 40,5 Std.")
        self.assertEqual(str(felder["#r-ws"]["value"]), "40.5")   # Zahlenfeld: Punkt, der Browser zeigt „40,5“
        self.assertEqual(tage, ["Mo", "Di", "Mi", "Do", "Fr"])                          # Samstag abgewählt
        self.assertEqual(gesendet, [])

    def test_teilzeit_20_laesst_dienst_und_kind_krank(self):
        """Debugging 29.11.2026, vorlagen: vorher setzte die Vorlage Dienst und Kind krank auf angestellt/gesetzlich."""
        felder, _, _ = self.eintragen("Teilzeit 20 Std.")
        self.assertEqual((str(felder["#r-ws"]["value"]), felder["#dv-wahl"]["value"], felder["#kk-dienst"]["value"], str(felder["#kk-max"]["value"])),
                         ("20", "eigen", "eigen", "3"))
        self.assertEqual(felder["#dv-eigen"]["style"], {})                             # „Eigene Frist“ bleibt sichtbar


@MIT_NODE
class UmzugBlatt(unittest.TestCase):
    """Das Blatt nennt nur Wege, die es gibt, und sagt nichts Falsches über die Module."""

    def blatt(self, konfig_=None, fern=False):
        """Rendert das Blatt für den Umzug mit Regeln und Fern-Zugang nach Wahl und liefert das HTML."""
        vorher = f"let FERN = {json.dumps(fern)}; let HTML = ''; const blatt = h => {{ HTML = h; }}; const weg = s => s;"
        g = lesen("grundlage.js")
        teil = g[g.index("const UMZUG_TITEL"):g.index("function umzugBlatt(")] + block(g, "function umzugBlatt(")
        return node("seiten/einstellungen_geraete.js", "(umzugBlatt(), HTML)", konfig=konfig_, vorher=vorher + teil)

    def test_schliessen_immer_da(self):
        for k, fern in ((None, False), ({"module_aus": ["abgleich", "sicherung"]}, False), (None, True)):
            self.assertIn('data-klick="blattZu"', self.blatt(k, fern))

    def test_fern_ohne_sicherung_behauptet_nicht_sync_sei_aus(self):
        """Freigegebene Oberfläche, Sicherung aus, Synchronisieren an (nur dort nicht einrichtbar): Der Hinweis darf nicht sagen,
        Synchronisieren sei ausgeschaltet."""
        html = self.blatt({"module_aus": ["sicherung"]}, fern=True)
        self.assertNotIn("Synchronisieren und Sicherung sind ausgeschaltet", html)

    def test_nur_sync_ohne_sicherung(self):
        html = self.blatt({"module_aus": ["sicherung"]})
        self.assertIn('href="#/sync"', html)
        self.assertNotIn('href="#/sicherung"', html)


if __name__ == "__main__":
    unittest.main()
