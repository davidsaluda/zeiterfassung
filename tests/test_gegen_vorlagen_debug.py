# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, Team Vorlagen (unabhängig vom Team geschrieben): Arbeitszeit-Vorlagen setzen nur Wochenstunden und
Arbeitstage, das Dienstverhältnis (Frist, Ansparen) und Kind krank bleiben, auch über Jahreswechsel, Schaltjahr, Feiertag und einen
Teilzeit-Abschnitt ab Datum (z. B. nach der Elternzeit). Dazu die Wahl des Dienstverhältnisses beim ersten Start bis „Fertig“ mit
kleinem Ersatz-DOM und die Sicherheit der Route (JSON-Kopf, fremde Seite, Grenzen, Fehler ohne Echo).

Server läuft je Test in einer Wegwerf-Datenbank; die Oberfläche läuft in Node mit erfundenen Antworten."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
import test_api as _api  # noqa: E402  (nur call/js, die Klassen dort nicht hier einsammeln)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402
from test_ui_daten_start import PROFILE, VORHER_EINRICHTUNG  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
JSON_KOPF = {"Content-Type": "application/json"}
BEAMTE_BY = {"dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "beamte_by"}


class DienstUeberDieRoute(unittest.TestCase):
    """PUT /api/konfig mit den Werten einer Vorlage nach einem selbst gewählten Dienstverhältnis."""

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

    def speichern(self, werte, modus="rueckwirkend", **mehr):
        """Speichert die Werte über PUT /api/konfig, prüft Status 200 und liefert die gespeicherten Werte."""
        s, r = self.js("PUT", "/api/konfig", {"modus": modus, "werte": werte, **mehr})
        self.assertEqual(s, 200, r)
        return r["werte"]

    def roh(self, daten, kopf):
        """Anfrage mit eigenen Köpfen; gibt Status und Text der Antwort."""
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/konfig", method="PUT", data=json.dumps(daten).encode(), headers=kopf)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode()

    def soll(self, iso):
        """Liefert das Soll des Tages zum ISO-Datum aus GET /api/monat in Minuten."""
        jahr, monat, t = map(int, iso.split("-"))
        return self.js("GET", f"/api/monat/{jahr}/{monat}")[1]["tage"][t - 1]["soll_konto_min"]

    def test_jede_vorlage_laesst_jedes_dienstverhaeltnis(self):
        for dienst in konfig.DIENSTVERHAELTNISSE:
            for kk in konfig.KIND_KRANK_DIENSTE:
                self.speichern({"dienstverhaeltnis": dienst, "kind_krank_dienst": kk})
                for name in konfig.VORLAGEN:
                    w = self.speichern(konfig.VORLAGEN[name])
                    self.assertEqual((w["dienstverhaeltnis"], w["kind_krank_dienst"]), (dienst, kk), (dienst, kk, name))

    def test_eigenes_kind_krank_limit_bleibt(self):
        self.speichern({"kind_krank_dienst": "eigen", "kind_krank_max": 3})
        w = self.speichern(konfig.VORLAGEN["Teilzeit 20 Std."])
        self.assertEqual((w["kind_krank_dienst"], konfig.kind_krank_grenze(w, 2026)), ("eigen", 3))

    def test_kind_krank_limit_0_bleibt(self):
        """Grenzfall 0 Tage als eigener Wert: die Vorlage macht daraus keine Vorgabe."""
        self.speichern({"kind_krank_dienst": "eigen", "kind_krank_max": 0})
        w = self.speichern(konfig.VORLAGEN["Vollzeit 40 Std."])
        self.assertEqual(konfig.kind_krank_grenze(w, 2026), 0)

    def test_jahreswechsel_vorlage_ab_1_1_laesst_beamte(self):
        """Teilzeit ab 01.01.2027 nach Beamte Bayern: Dezember Vollzeit, Januar 6 Std.; Frist 2027 und 2028 am 30.06., Kind krank 2027 nach Vorgabe 8."""
        self.speichern({**konfig.VORLAGEN["Vollzeit 40 Std."], **BEAMTE_BY})
        self.speichern(konfig.VORLAGEN["Teilzeit 30 Std."], modus="ab_datum_folgend", ab="2027-01-01")
        self.assertEqual(self.soll("2026-12-29"), 480)
        self.assertEqual(self.soll("2027-01-04"), 360)
        w2027 = konfig.fuer(date(2027, 1, 1))
        self.assertEqual((w2027["dienstverhaeltnis"], w2027["wochenstunden"]), ("beamte_by", 30.0))
        self.assertEqual(konfig.kind_krank_grenze(w2027, 2027), 8)
        self.assertEqual(konfig.kind_krank_grenze(konfig.fuer(date(2026, 12, 31)), 2026), 12)
        for j in (2027, 2028):
            self.assertEqual(bericht._frist_regel(self.db, j), (date(j, 6, 30), True, True), j)

    def test_schaltjahr_29_februar_teilzeit_30_und_frist(self):
        self.speichern(BEAMTE_BY)
        self.speichern(konfig.VORLAGEN["Teilzeit 30 Std."])
        self.db.tag_setzen(date(2024, 1, 1), 0, 0, "", "Beginn")  # Gleitzeit-Konto beginnt hier, sonst zählt 2024 kein Soll (woche.konto_beginn)
        self.assertEqual(self.soll("2024-02-29"), 360)                                   # Donnerstag, kein Sondertag
        self.assertEqual(bericht._frist_regel(self.db, 2028), (date(2028, 6, 30), True, True))

    def test_feiertag_ohne_soll_dienst_bleibt(self):
        self.speichern(BEAMTE_BY)
        w = self.speichern(konfig.VORLAGEN["Vollzeit 40,5 Std."])
        self.assertEqual(self.soll("2027-01-06"), 0)                                      # Heilige Drei Könige (Bayern), Mittwoch
        self.assertEqual(w["dienstverhaeltnis"], "beamte_by")

    def test_teilzeit_abschnitt_mitten_im_jahr_laesst_eigene_frist(self):
        """Elternzeit vorbei, Teilzeit 20 Std. ab 01.07.2027: davor und danach dieselbe eigene Frist 30.09. mit Ansparen."""
        self.speichern({**konfig.VORLAGEN["Vollzeit 40 Std."], "dienstverhaeltnis": "eigen", "resturlaub_frist": "09-30", "resturlaub_ansparen": True})
        self.speichern(konfig.VORLAGEN["Teilzeit 20 Std."], modus="ab_datum_folgend", ab="2027-07-01")
        for tag, ws in ((date(2027, 6, 30), 40.0), (date(2027, 7, 1), 20.0)):
            w = konfig.fuer(tag)
            self.assertEqual((w["wochenstunden"], w["dienstverhaeltnis"], w["resturlaub_frist"], w["resturlaub_ansparen"]), (ws, "eigen", "09-30", True), tag)
        self.assertEqual(self.soll("2027-07-01"), 240)
        self.assertEqual(bericht._frist_regel(self.db, 2028), (date(2028, 9, 30), True, True))

    def test_erster_start_teilzeit_30_und_beamte_in_einem_schreiben(self):
        """So sendet „Fertig“: Vorlage plus Beamte Bayern, Kind krank gleich mit auf Beamte Bayern (2026: 12 Tage, danach 8)."""
        w = self.speichern({**konfig.VORLAGEN["Teilzeit 30 Std."], **BEAMTE_BY})
        self.assertEqual((w["wochenstunden"], w["dienstverhaeltnis"], w["kind_krank_dienst"]), (30.0, "beamte_by", "beamte_by"))
        self.assertEqual(bericht._frist_regel(self.db, 2027), (date(2027, 6, 30), True, True))
        self.assertEqual((konfig.kind_krank_grenze(w, 2026), konfig.kind_krank_grenze(w, 2027)), (12, 8))   # Jahreswechsel

    def test_null_stunden_mit_dienst_abgelehnt_nichts_geaendert(self):
        s, r = self.js("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {**konfig.VORLAGEN["Teilzeit 20 Std."], "wochenstunden": 0, **BEAMTE_BY}})
        self.assertEqual(s, 400, r)
        w = self.js("GET", "/api/konfig")[1]["werte"]
        self.assertEqual((w["dienstverhaeltnis"], w["kind_krank_dienst"]), ("angestellt", "gesetzlich"))  # ganz oder gar nicht

    def test_ohne_json_kopf_abgelehnt(self):
        s, _ = self.roh({"modus": "rueckwirkend", "werte": {**konfig.VORLAGEN["Teilzeit 30 Std."], "dienstverhaeltnis": "beamte_by"}}, {"Content-Type": "text/plain"})
        self.assertIn(s, (403, 415))
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["dienstverhaeltnis"], "angestellt")

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({**JSON_KOPF, "Origin": "https://boese.example"}, {**JSON_KOPF, "Sec-Fetch-Site": "cross-site"}):
            s, _ = self.roh({"modus": "rueckwirkend", "werte": {**konfig.VORLAGEN["Teilzeit 20 Std."], "dienstverhaeltnis": "eigen"}}, kopf)
            self.assertEqual(s, 403, kopf)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["dienstverhaeltnis"], "angestellt")

    def test_alter_vorlagenname_als_dienst_abgelehnt_ohne_echo(self):
        """Eine alte Seite oder ein Angreifer schickt den früheren Vorlagennamen oder Markup als Dienstverhältnis: 400, nichts zurückgespielt."""
        for boese in ("Beamte Bayern", "<img src=x onerror=1>", "", None, 1):
            s, text = self.roh({"modus": "rueckwirkend", "werte": {**konfig.VORLAGEN["Vollzeit 40 Std."], "dienstverhaeltnis": boese}}, JSON_KOPF)
            self.assertEqual(s, 400, boese)
            self.assertNotIn("<img", text)
            self.assertNotIn("Traceback", text)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["dienstverhaeltnis"], "angestellt")


@MIT_NODE
class ErsterStartDienstWahl(unittest.TestCase):
    """Schritt 3 mit Ersatz-DOM: echtes einrichtungMerken liest #ei-dv, die Vorlage ändert es nicht, „Fertig“ sendet beides."""

    ANTWORT = {"PUT /konfig": {"werte": {}}, "PUT /einrichtung": {"ok": True}}

    def karte(self, werte, konfig_=None):
        """Rendert Schritt 3 der Karte „Erster Start“ mit den Werten und liefert das HTML."""
        return node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 3, pr: {json.dumps(PROFILE)}, werte: {json.dumps(werte)}}}, einrichtungKarte())",
                    konfig=konfig_, vorher=VORHER_EINRICHTUNG)

    def ablauf(self, dienst_im_feld, schritte):
        """Ersatz-DOM für Schritt 3; einrichtungZeichnen schreibt die Werte zurück in die Felder wie das echte Neuzeichnen."""
        dom = (VORHER_EINRICHTUNG + f""" const F = {{"#ei-ws": {{value: "40"}}, "#ei-dv": {{value: {json.dumps(dienst_im_feld)}}}}};
const TAGE = ["Mo","Di","Mi","Do","Fr"].map(v => ({{value: v, checked: true}}));
const $ = s => F[s]; const document = {{querySelectorAll: s => s === "#ei-tage input:checked" ? TAGE.filter(t => t.checked) : []}};
einrichtungZeichnen = () => {{ const w = EINRICHTUNG.werte; F["#ei-ws"].value = String(w.wochenstunden ?? 40);
  TAGE.forEach(t => {{ t.checked = String(w.arbeitstage ?? "Mo,Di,Mi,Do,Fr").split(",").includes(t.value); }});
  F["#ei-dv"].value = w.dienstverhaeltnis ?? F["#ei-dv"].value; }};
const toast = () => {{}}; darstellung = () => {{}}; einrichtungEnde = async () => {{}}; rundgangAngebot = () => {{}};""")
        return node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 3, pr: null, werte: {{}}}}, {schritte}, einrichtungFertig()).then(() => GESENDET[0][2].werte)",
                    api=self.ANTWORT, vorher=dom)

    def test_ab_werk_angestellte_genau_eine_auswahl(self):
        html = self.karte({})
        self.assertEqual(html.count(" selected"), 1)
        self.assertIn('<option value="angestellt" selected>', html)

    def test_geltende_regel_beamte_wird_vorgeschlagen(self):
        """Ohne Eingabe gilt die geltende Regel (z. B. Einrichtung nach „Überspringen“ erneut): Beamte Bayern bleibt gewählt."""
        self.assertIn('<option value="beamte_by" selected>', self.karte({}, {"dienstverhaeltnis": "beamte_by"}))

    def test_eingabe_schlaegt_geltende_regel(self):
        html = self.karte({"dienstverhaeltnis": "eigen"}, {"dienstverhaeltnis": "beamte_by"})
        self.assertIn('<option value="eigen" selected>', html)
        self.assertNotIn('<option value="beamte_by" selected>', html)

    def test_auswahl_hat_sichtbare_beschriftung_und_vorlagen_gruppe(self):
        html = self.karte({})
        self.assertIn('<label for="ei-dv">', html)
        self.assertIn('id="ei-dv"', html)
        self.assertIn('role="group" aria-label="Arbeitszeit-Vorlagen"', html)
        self.assertEqual(html.count('<button type="button" data-klick="einrichtungVorlage"'), len(konfig.VORLAGEN))

    def test_beamte_gewaehlt_dann_teilzeit_30_sendet_beides(self):
        werte = self.ablauf("beamte_by", "einrichtungVorlage('Teilzeit 30 Std.')")
        self.assertEqual((werte["dienstverhaeltnis"], werte["wochenstunden"], werte["arbeitstage"]), ("beamte_by", "30", "Mo,Di,Mi,Do,Fr"))
        self.assertEqual(werte["kind_krank_dienst"], "beamte_by")   # Entscheidung des Entwicklers: beim ersten Start gleich mit

    def test_mehrere_vorlagen_hintereinander_lassen_dienst(self):
        werte = self.ablauf("eigen", "einrichtungVorlage('Vollzeit 40,5 Std.'), einrichtungVorlage('Teilzeit 20 Std.')")
        self.assertEqual((werte["dienstverhaeltnis"], werte["wochenstunden"]), ("eigen", "20"))
        self.assertNotIn("kind_krank_dienst", werte)

    def test_ohne_wahl_sendet_angestellte(self):
        werte = self.ablauf("angestellt", "einrichtungVorlage('Vollzeit 40 Std.')")
        self.assertEqual(werte["dienstverhaeltnis"], "angestellt")
        self.assertNotIn("kind_krank_dienst", werte)                 # Angestellte: Kind krank bleibt gesetzlich

    def test_erst_beamte_dann_angestellte_sendet_kein_kind_krank(self):
        werte = self.ablauf("beamte_by", "einrichtungVorlage('Vollzeit 40 Std.'), F['#ei-dv'].value = 'angestellt'")
        self.assertEqual(werte["dienstverhaeltnis"], "angestellt")
        self.assertNotIn("kind_krank_dienst", werte)


class DokuUndHilfeOhneBeamtenVorlage(unittest.TestCase):
    """Hilfe und Hinweis unter Einstellungen nennen „Beamte Bayern“ nicht mehr als Arbeitszeit-Vorlage."""

    def test_hilfe_anfang(self):
        text = lesen("seiten/hilfe.js").split("anfang: {")[1].split("\n")[0]
        self.assertIn("Arbeitszeit-Vorlagen", text)
        vorlagen = text.split("Arbeitszeit-Vorlagen")[1].split(")")[0]      # Klammer mit den Vorlagen
        self.assertNotIn("Beamte Bayern", vorlagen)
        self.assertIn("stellt hier auch Kind krank auf Beamte Bayern um", text)   # Kopplung nur beim ersten Start (Entscheidung des Entwicklers 29.11.2026)

    def test_hinweis_einstellungen_verspricht_kein_dienst_eintragen(self):
        karte = block(lesen("seiten/einstellungen_arbeitszeit.js"), "function arbeitszeitGruppe(")   # U7: Gruppe „Arbeitszeit“ der Karte Regeln
        hinweis = karte.split("Vorlage:")[1].split("</p>")[0]
        self.assertNotIn("Kind krank in ihren Karten ein", hinweis)
        self.assertIn("Dienstverhältnis bleibt", hinweis)


if __name__ == "__main__":
    unittest.main()
