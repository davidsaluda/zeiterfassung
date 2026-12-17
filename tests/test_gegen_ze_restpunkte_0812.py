# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu den Restpunkten A2 bis A4 (Plan 08.12.2026), unabhängig vom Bauteam geschrieben.

A2: Name der Tagesgrenze folgt der Einstellung des Tages (ganze Stunden „9-Stunden-Grenze“, sonst „Tagesgrenze 9:30 h“, abgeschaltet keine Zeile,
vor regeln.KAPPZEIT_AB unverändert 10 Stunden). A3: „ab“ und andere Datumseingaben von 1970 bis 2200, 400 ohne Echo und ohne interne Details.
A4: Auf GitHub Pages fragt netzSync die Ablage gar nicht erst ab. Nur erfundene Tage, keine echten Daten."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, WURZEL)
import server  # noqa: E402
from daten import demo, konfig, stempel  # noqa: E402
from kern import regeln  # noqa: E402
from tests.test_webapp import design_pruefung, js_ausfuehren, js_auszug  # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402
from webtext import lesen  # noqa: E402

NODE = shutil.which("node")
NACH_STICHTAG = "2027-01-05"                             # Dienstag nach regeln.KAPPZEIT_AB
VOR_STICHTAG = "2026-11-25"                              # letzter Tag vor regeln.KAPPZEIT_AB
SCHALTTAG = "2028-02-29"
BOESE = "<img src=x onerror=alert(1)>"


# ---- A2: Name der Tagesgrenze

GRENZE_TEILE = ("KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "ZEHN_STUNDEN_MIN", "freigabeGrenze", "grenzeName")
BAND_TEILE = (*GRENZE_TEILE, "FEIERABEND_SOLL", "feierabendGrenze", "feierabendTeil", "feierabendTeile", "grenzeKachelHtml", "feierabendKachel")


def konfig_js(minuten: int, an: bool = True) -> str:
    """Platzhalter KONFIG der Oberfläche mit der Tagesgrenze minuten (an oder abgeschaltet)."""
    return f"const KONFIG = {json.dumps({'tagesgrenze_an': an, 'tagesgrenze_min': minuten})};"


def name_js(datum: str, minuten: int, an: bool = True) -> str:
    """grenzeName(datum) der Oberfläche bei der Tagesgrenze minuten."""
    return js_ausfuehren(GRENZE_TEILE, konfig_js(minuten, an), f"grenzeName({json.dumps(datum)})")


def band_js(aufruf: str, datum: str, minuten: int, an: bool) -> object:
    """aufruf (feierabendTeile/feierabendKachel) bei laufender Uhr seit 08:00 am Tag datum, Soll und Grenze um 16:30 und 17:30 vom Server gemeldet."""
    vorab = konfig_js(minuten, an) + f"""
let stempelDaten = {{laeuft: true, start: "{datum}T08:00:00", start_datum: "{datum}", soll_erreicht_um: "{datum}T16:30:00", grenze_10h_um: "{datum}T17:30:00"}};
const stempelSekunden = () => 3600;"""
    return js_ausfuehren(BAND_TEILE, vorab, aufruf)


@unittest.skipUnless(NODE, "node fehlt")
class GegenGrenzeNameNachEinstellung(unittest.TestCase):
    """Name der Tagesgrenze nach dem Stichtag: ganze Stunden mit Bindestrich, sonst „Tagesgrenze h:mm h“."""
    def test_ab_werk_zehn_stunden(self):
        self.assertEqual(name_js(NACH_STICHTAG, 600), "10-Stunden-Grenze")

    def test_neun_stunden(self):
        self.assertEqual(name_js(NACH_STICHTAG, 540), "9-Stunden-Grenze")

    def test_halbe_stunde_als_uhrzeit(self):
        self.assertEqual(name_js(NACH_STICHTAG, 570), "Tagesgrenze 9:30 h")

    def test_viertelstunde_als_uhrzeit(self):
        self.assertEqual(name_js(NACH_STICHTAG, 585), "Tagesgrenze 9:45 h")

    def test_einstellige_minuten_mit_null(self):
        self.assertEqual(name_js(NACH_STICHTAG, 545), "Tagesgrenze 9:05 h")

    def test_schalttag(self):
        self.assertEqual(name_js(SCHALTTAG, 570), "Tagesgrenze 9:30 h")

    def test_jahreswechsel_beide_tage_gleich(self):
        for datum in ("2027-12-31", "2028-01-01"):
            with self.subTest(datum=datum):
                self.assertEqual(name_js(datum, 480), "8-Stunden-Grenze")

    def test_vor_dem_stichtag_unveraendert(self):
        """Tage vor KAPPZEIT_AB behalten die feste 10-Stunden-Grenze, gleich was eingestellt ist."""
        for minuten, an in ((570, True), (540, True), (540, False)):
            with self.subTest(minuten=minuten, an=an):
                self.assertEqual(name_js(VOR_STICHTAG, minuten, an), "10-Stunden-Grenze")


@unittest.skipUnless(NODE, "node fehlt")
class GegenGrenzeAbgeschaltet(unittest.TestCase):
    """Abgeschaltete Tagesgrenze: Band und Kachel nennen keine Grenze, auch wenn ein alter Stand noch einen Zeitpunkt liefert."""
    def test_band_nur_mit_soll(self):
        self.assertEqual(band_js("feierabendTeile()", NACH_STICHTAG, 540, False), ["Soll erreicht um 16:30"])

    def test_kachel_ohne_grenze(self):
        self.assertEqual(band_js(f"feierabendKachel({json.dumps(NACH_STICHTAG)})", NACH_STICHTAG, 540, False), "")

    def test_eingeschaltet_mit_uhrzeit_im_band(self):
        self.assertEqual(band_js("feierabendTeile()", NACH_STICHTAG, 570, True), ["Soll erreicht um 16:30", "Tagesgrenze 9:30 h um 17:30"])

    def test_band_html_haelt_zahl_und_h_zusammen(self):
        """Das Band geht per innerHTML an der Seitenbehandlung vorbei: festes Leerzeichen vor „h“ schon im HTML."""
        vorab = konfig_js(570, True) + f"""
let stempelDaten = {{laeuft: true, start: "{NACH_STICHTAG}T08:00:00", start_datum: "{NACH_STICHTAG}", soll_erreicht_um: "{NACH_STICHTAG}T16:30:00", grenze_10h_um: "{NACH_STICHTAG}T17:30:00"}};
const stempelSekunden = () => 3600;"""
        html = js_ausfuehren((*BAND_TEILE, "feierabendHtml", "ZAHL_VOR_PROZENT", "ZAHL_VOR_EINHEIT", "WERTPAAR", "SPANNE", "ORDNUNGSZAHL", "STUNDEN_GRENZE", "festText"), vorab, "[feierabendHtml(), feierabendKachel(" + json.dumps(NACH_STICHTAG) + ")]")
        for h in html:
            self.assertIn("Tagesgrenze 9:30 h", h)

    def test_vor_dem_stichtag_bleibt_die_zeile(self):
        """Vor KAPPZEIT_AB gilt fest 10 Stunden: auch mit abgeschalteter Regel steht die Grenze im Band."""
        self.assertEqual(band_js("feierabendTeile()", VOR_STICHTAG, 540, False), ["Soll erreicht um 16:30", "10-Stunden-Grenze um 17:30"])


class GegenGrenzeDesTagesVersioniert(unittest.TestCase):
    """Der Zeitpunkt der Grenze (grenze_10h_um) folgt der Version der Regeln, die am Tag des Beginns gilt, auch über den Jahreswechsel."""
    def setUp(self):
        """Neue Version ab 01.01.2028 mit 9 Stunden; Voreinstellungen danach zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.aendern({"tagesgrenze_min": 540}, "ab_datum", "2028-01-01")

    def grenze_um(self, tag: date) -> int:
        """Minute der Wanduhr, zu der die Grenze bei Beginn 08:00 am Tag tag erreicht ist."""
        um = stempel._live(frisch(), datetime(tag.year, tag.month, tag.day, 8, 0), "ho")["grenze_10h_um"]
        return int(um[11:13]) * 60 + int(um[14:16])

    def test_neue_version_eine_stunde_frueher(self):
        self.assertEqual(self.grenze_um(date(2027, 12, 31)) - self.grenze_um(date(2028, 1, 1)), 60)

    def test_abgeschaltet_kein_zeitpunkt(self):
        konfig.aendern({"tagesgrenze_an": False}, "ab_datum", "2028-02-29")
        self.assertEqual(stempel._live(frisch(), datetime(2028, 2, 29, 8, 0), "ho")["grenze_10h_um"], "")


class GegenDemoGrenzeAusDemProfil(unittest.TestCase):
    """Die Demo setzt die Freigabe nach der Tagesgrenze des Profils, nicht nach festen 10 Stunden."""
    SAMEN = range(8)

    def setUp(self):
        """Voreinstellungen vor und nach dem Test zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def tage(self, werte: dict) -> list:
        """Demo-Tage ab KAPPZEIT_AB über alle Samen nach den Regeln werte (rückwirkend)."""
        konfig.aendern(werte, "rueckwirkend")
        alle = []
        for samen in self.SAMEN:
            db = frisch()
            demo.befuellen(db, date(2031, 6, 18), samen)
            alle += [t for t in db.tage_alle() if t.datum >= regeln.KAPPZEIT_AB and t.ho + t.dst > 0]
        return alle

    def test_freigabe_ueber_neuneinhalb_stunden(self):
        tage = self.tage({"tagesgrenze_an": True, "tagesgrenze_min": 570})
        self.assertTrue(tage)
        self.assertEqual([t.datum for t in tage if bool(t.freigabe) != (t.ho + t.dst > 570)], [])

    def test_abgeschaltet_nie_freigabe(self):
        self.assertEqual([t.datum for t in self.tage({"tagesgrenze_an": False}) if t.freigabe], [])


class GegenTexteOhneFesteZehn(unittest.TestCase):
    """Hilfe und Design-Prüfung kennen die neue Schreibweise „Tagesgrenze 9:30 h“ (die Hilfe setzt den Namen über grenzeName ein)."""
    def test_hilfe_nennt_den_namen_der_einstellung(self):
        hilfe = lesen("seiten/hilfe.js")
        self.assertIn("{grenze_name}", hilfe)
        self.assertNotIn("10-Stunden-Grenze", hilfe)

    def test_kappzeit_hilfe_ohne_feste_zehn_stunden_im_haken(self):
        """Die Hilfe „kappzeit“ nennt die Tagesgrenze als Einstellung, den Haken nur als Beispiel nach ihr (A2)."""
        hilfe = lesen("seiten/hilfe.js")
        self.assertNotIn("ohne die Freigabe „Über 10 Stunden“", hilfe)
        self.assertIn("ohne Freigabe am Tag alles über der Tagesgrenze (ab Werk 10 Stunden nach der Pause)", hilfe)
        self.assertIn("Der Haken für die Freigabe heißt wie die Grenze, etwa „Über 9 Stunden freigegeben“.", hilfe)

    def test_einstellung_ohne_festen_haken_namen(self):
        """Unter dem Schalter Tagesgrenze steht kein fester Haken-Name (bei 9 oder 9:30 Stunden hieße er anders)."""
        seite = lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertIn("Arbeitszeit netto darüber verfällt ohne Freigabe am Tag", seite)
        self.assertNotIn("Über 10 Stunden freigegeben", seite)

    def test_konfig_kommentar_ohne_festen_haken_namen(self):
        """Der Kommentar zur Kappzeit in konfig.py nennt die Freigabe am Tag, nicht den Haken ab Werk."""
        with open(os.path.join(WURZEL, "app", "daten", "konfig.py"), encoding="utf-8") as f:
            quelle = f.read()
        self.assertNotIn("Über 10 Stunden freigegeben", quelle)
        self.assertIn("netto über der Tagesgrenze ohne Freigabe am Tag auch", quelle)

    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
    def test_readme_feierabend_nach_der_tagesgrenze(self):
        """README „Feierabend“: grenze_10h_um folgt regeln.tagesgrenze, nicht fest 10 Stunden."""
        with open(os.path.join(WURZEL, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertNotIn("bzw. 10 Stunden Arbeitszeit erreicht sind", readme)
        self.assertIn("bzw. die Tagesgrenze des Tages (ab Werk 10 Stunden, vor `regeln.KAPPZEIT_AB` fest 10 Stunden; abgeschaltet leer) erreicht ist", readme)

    def test_design_pruefung_hat_einen_zustand_mit_neuneinhalb_stunden(self):
        self.assertTrue("Tagesgrenze 9:30 h" in design_pruefung(), "kein Zustand mit „Tagesgrenze 9:30 h“")


# ---- A3: Datumseingaben von 1970 bis 2200

AUSSERHALB = ("1960-01-01", "1969-12-31", "2201-01-01")
KAPUTT = ("2027-02-29", "2027-13-01", "2027-00-10", "", "1960-01-01" + BOESE)
GRENZEN_GUT = ("1970-01-01", "2200-12-31", SCHALTTAG)


class GegenAbDatumImKern(unittest.TestCase):
    """konfig.aendern prüft „ab“ selbst (nicht erst die Route): außerhalb und kaputt KonfigFehler(AB_FEHLER), Grenzen und Schalttag gültig."""
    def setUp(self):
        """Voreinstellungen vor und nach dem Test zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_ausserhalb_und_kaputt_abgewiesen(self):
        for modus in ("ab_datum", "ab_datum_folgend"):
            for ab in (*AUSSERHALB, *KAPUTT):
                with self.subTest(modus=modus, ab=ab), self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.aendern({"tagesgrenze_min": 540}, modus, ab)
                self.assertEqual(str(f.exception), konfig.AB_FEHLER)
        self.assertEqual([v["ab"] for v in konfig.VERSIONEN], [konfig.BEGINN])

    def test_grenzen_und_schalttag_gueltig(self):
        for ab in GRENZEN_GUT:
            with self.subTest(ab=ab):
                konfig.aendern({"tagesgrenze_min": 540}, "ab_datum", ab)
                self.assertIn(ab, [v["ab"] for v in konfig.VERSIONEN])


class GegenDatumUeberHttp(unittest.TestCase):
    """Routen mit Datum an einem eigenen Server: 400 mit fester Meldung, ohne Echo, ohne Traceback; Schutz vor der Prüfung."""
    def setUp(self):
        """Startet je Test einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        konfig.zuruecksetzen()
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.aufraeumen)

    def aufraeumen(self):
        """Stoppt den Server, setzt die Voreinstellungen zurück und räumt den Wegwerf-Ordner weg."""
        self.httpd.shutdown()
        self.httpd.server_close()
        konfig.zuruecksetzen()
        shutil.rmtree(self.ordner, True)

    def js(self, methode: str, pfad: str, daten, kopf=None) -> tuple:
        """Anfrage mit JSON-Körper (ab Werk mit JSON-Kopf); (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request(methode, pfad, body=None if daten is None else json.dumps(daten).encode(), headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def versionen(self) -> list:
        """Daten „ab“ aller Versionen aus GET /api/konfig."""
        return [v["ab"] for v in json.loads(self.js("GET", "/api/konfig", None)[1])["versionen"]]

    def ohne_details(self, text: str, eingabe: str) -> None:
        """Meldung ohne Echo der Eingabe und ohne interne Details."""
        for teil in (eingabe, "onerror", "Traceback", "File \"", "Error"):
            if teil:
                self.assertNotIn(teil, text)

    def test_konfig_ab_ausserhalb_400(self):
        for modus in ("ab_datum", "ab_datum_folgend"):
            for ab in (*AUSSERHALB, *KAPUTT):
                with self.subTest(modus=modus, ab=ab):
                    s, text = self.js("PUT", "/api/konfig", {"modus": modus, "ab": ab, "werte": {"tagesgrenze_min": 540}})
                    self.assertEqual((s, json.loads(text)), (400, {"fehler": konfig.AB_FEHLER}))
                    self.ohne_details(text, ab)
        self.assertEqual(self.versionen(), [konfig.BEGINN])

    def test_konfig_ab_an_den_grenzen_200(self):
        for ab in GRENZEN_GUT:
            with self.subTest(ab=ab):
                self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ab_datum", "ab": ab, "werte": {"tagesgrenze_min": 540}})[0], 200)
        self.assertTrue(set(GRENZEN_GUT) <= set(self.versionen()))

    def test_ohne_modus_legt_keine_version_ausserhalb_an(self):
        """Ohne Modus (ab Werk ab_heute) mit „ab“ 1960: 200 oder 400, nie 500, keine Version außerhalb 1970 bis 2200, kein Echo."""
        for ab in AUSSERHALB:
            with self.subTest(ab=ab):
                s, text = self.js("PUT", "/api/konfig", {"ab": ab, "werte": {}})
                self.assertIn(s, (200, 400))
                if s == 400:
                    self.ohne_details(text, ab)
                self.assertFalse([v for v in self.versionen() if v != konfig.BEGINN and not "1970" <= v[:4] <= "2200"])

    def test_fremde_seite_und_falscher_kopf_vor_der_pruefung(self):
        daten = {"modus": "ab_datum", "ab": "1960-01-01", "werte": {}}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "https://boese.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.js("PUT", "/api/konfig", daten, kopf)[0], (403, 415))
        self.assertEqual(self.versionen(), [konfig.BEGINN])

    def test_startwerte_ausserhalb_400(self):
        for ab in AUSSERHALB:
            with self.subTest(ab=ab):
                s, text = self.js("PUT", "/api/startwerte", {"ab": ab, "ho": "0:00", "dst": "0:00"})
                self.assertEqual(s, 400)
                self.ohne_details(text, ab)

    def test_abschnitt_ausserhalb_400(self):
        for von, bis in (("1960-01-01", "1970-12-31"), ("2200-01-01", "2201-01-01")):
            with self.subTest(von=von, bis=bis):
                s, text = self.js("POST", "/api/abschnitt", {"von": von, "bis": bis, "wochenstunden": 20, "art": "teilzeit"})
                self.assertEqual(s, 400)
                self.ohne_details(text, von if von.startswith("1960") else bis)
        self.assertEqual(json.loads(self.js("GET", "/api/abschnitte", None)[1])["abschnitte"], [])


# ---- A4: GitHub Pages ohne /api/ablage

def sync_abrufe(host: str) -> list:
    """Abrufe von netzSync allein (ohne netzAutomatik vorher, KEINE_ABLAGE noch false) auf dem Rechner host."""
    vorab = f"""const PLATTFORM = "browser", EIGEN = "/mobil/", location = {{hostname: {json.dumps(host)}}}, liste = [];
let netzLaeuft = false, NETZ = false, KEINE_ABLAGE = false, rueckId = null;
const syncErlaubt = () => true, ohneNetz = () => false, netzFrist = () => undefined, netzNochmal = () => {{}}, STAFFEL = [], SERVERFEHLER_AB = 500, autoLokal = () => true;
let NETZ_NOCHMAL = false, NETZ_EIGENE = "", NETZ_LISTE = ""; const ablageAbgelaufen = () => false, ablageAbdruck = () => "", syncSymbolLaden = async () => {{}}, ABLAGE_ANMELDUNG = "x", ablageListePruefen = () => {{}}, SEITE_TAKT = 1;   // seit 16.12.2026 (Web-Sync)
const fetch = async a => {{ liste.push(a); return {{ok: false, status: 404}}; }};"""
    teile = "\n".join(js_auszug(lesen("app.js"), n) for n in ("ABLAGE", "aufPages", "netzSync"))
    prog = f"{vorab}\n{teile}\nnetzSync().then(() => console.log(JSON.stringify(liste)));"
    return json.loads(subprocess.run([NODE, "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(NODE, "node fehlt")
class GegenPagesOhneAbfrage(unittest.TestCase):
    """Auf GitHub Pages fragt schon der erste netzSync nicht nach der Ablage; eigene Server fragen weiter."""
    def test_pages_fragt_nie(self):
        for host in ("jemand.github.io", "a.b.github.io"):
            with self.subTest(host=host):
                self.assertEqual(sync_abrufe(host), [])

    def test_eigener_server_fragt_weiter(self):
        for host in ("github.io", "meingithub.io", "github.io.boese.example", "localhost"):
            with self.subTest(host=host):
                self.assertEqual(sync_abrufe(host)[:1], ["../api/ablage"])

    def test_pruefung_steht_vor_dem_ersten_abruf(self):
        """Im Quelltext von netzSync steht aufPages() vor dem ersten fetch und hängt nicht mehr an KEINE_ABLAGE."""
        code = js_auszug(lesen("app.js"), "netzSync")
        self.assertLess(code.index("aufPages()"), code.index("fetch("))
        self.assertFalse(re.search(r"KEINE_ABLAGE\s*&&\s*aufPages\(\)", code))


if __name__ == "__main__":
    unittest.main()
