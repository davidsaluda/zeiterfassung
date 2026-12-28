# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Liste der Geräte auf der Seite Synchronisieren (Entscheidung des Entwicklers vom 01.12.2026): je Gerät eigener Name, Fassung, Gerät grob und
zuletzt synchronisiert. Die Angaben stehen verschlüsselt in der Sync-Datei des Geräts (Feld „angaben“ im Inhalt), nie im Dateinamen."""
import importlib.util
import json
import os
import random
import re
import sys
import types
import tempfile
import unittest
from datetime import date
from unittest import mock

from daten import demo
from daten import sicherung
from daten import sync
from routen import routen_sync
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen

PASSWORT = "geraeteliste-probe-wort"
SAFARI_IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1")
CHROME_ANDROID = ("Mozilla/5.0 (Linux; Android 15; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36")
EDGE_WINDOWS = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")
FIREFOX_LINUX = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"
SAFARI_MAC = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15")
NAME_VERBOTEN_BEISPIELE = ("\x85", "\x9b", " ", " ", "؜")   # C1-Steuerzeichen, Zeilentrenner, arabisches Bidi-Zeichen


def name_setzen(daten_ordner, name):
    """Setzt den eigenen Gerätenamen über den Weg der Route PUT /api/abgleich (SyncRouten._sync_einstellen): prüfen, dann in der Gerätedatei ablegen."""
    routen_sync.SyncRouten()._sync_einstellen(daten_ordner, {"geraet_name": name})


class ZweiGeraete(unittest.TestCase):
    """Zwei Geräte mit eigenem Datenordner an einem gemeinsamen Ziel im Speicher."""

    def setUp(self):
        """Legt zwei Geräte mit eigenem Datenordner an einem gemeinsamen Ziel im Speicher an."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.ziel = TestZiel("lokal")
        (self.a, self.ordner_a), (self.b, self.ordner_b) = self.geraet("a"), self.geraet("b")

    def geraet(self, name):
        """Legt Ordner und Datenbank eines Geräts mit Passwort an und liefert beide."""
        return testhilfen.geraet_anlegen(self.t.name, name, PASSWORT, "zeiterfassung.db")

    def sync_a(self, **umgebung):
        """Synchronisiert Gerät a mit den gegebenen Umgebungswerten."""
        with mock.patch.dict(os.environ, umgebung):
            return sync.synchronisieren(self.a, self.ordner_a, self.ziel)

    def andere_von_b(self):
        """Synchronisiert Gerät b und liefert die anderen Geräte aus seiner Sicht."""
        sync.synchronisieren(self.b, self.ordner_b, self.ziel, PASSWORT)
        return sync.stand(self.b, self.ordner_b, None)["andere_geraete"]

    def datei_a(self):
        """Liefert den Namen der Sync-Datei von Gerät a."""
        return sicherung.sync_name(sicherung.geraet_lesen(self.ordner_a)["geraet"])


class AngabenInDerSyncDatei(ZweiGeraete):
    """Prüft Name, Fassung und Modell eines Geräts in der Sync-Datei, ohne den Namen lesbar abzulegen, und alte Dateien ohne Angaben."""
    def test_anderes_geraet_zeigt_name_fassung_und_modell(self):
        name_setzen(self.ordner_a, "Diensthandy")
        self.sync_a(HO_PLATTFORM="android", HO_GERAET="Google Pixel 8")
        g = self.andere_von_b()[0]
        self.assertEqual((g["eigener_name"], g["fassung"], g["modell"], g["alt"]), ("Diensthandy", "android", "Google Pixel 8", False))
        self.assertTrue(g["erstellt"])                                   # zuletzt synchronisiert (Zeit der Datei)

    def test_ohne_eigenen_namen_leer_die_oberflaeche_nimmt_die_vorgabe(self):
        self.sync_a(HO_PLATTFORM="desktop", HO_GERAET="")
        g = self.andere_von_b()[0]
        self.assertEqual((g["eigener_name"], g["fassung"]), ("", "desktop"))

    def test_name_steht_weder_im_dateinamen_noch_lesbar_in_der_datei(self):
        name_setzen(self.ordner_a, "Laptop Zuhause")
        self.sync_a(HO_PLATTFORM="desktop")
        for name, roh in self.ziel.dateien.items():
            self.assertNotIn("Laptop", name)
            self.assertNotIn("Laptop".encode(), roh)

    def test_aeltere_datei_ohne_angaben_gilt_als_aeltere_app(self):
        g = sicherung.geraet_lesen(self.ordner_a)
        inhalt = json.loads(sync.paket(self.a))
        inhalt.pop("angaben", None)
        self.ziel.dateien[self.datei_a()] = sicherung.packen(json.dumps(inhalt).encode(), "abgleich", bytes.fromhex(g["schluessel"]),
                                                             bytes.fromhex(g["salz"]), g["runden"], g["geraet"], "2026-11-20T08:00:00")
        e = self.andere_von_b()[0]
        self.assertEqual((e["alt"], e["eigener_name"], e["fassung"], e["modell"]), (True, "", "", ""))

    def test_nicht_lesbare_datei_gilt_nicht_als_aeltere_app(self):
        """Anderes Passwort: Die Datei zählt als aktiv (gesperrt), ist aber nie gelesen. Kein „ältere App-Version“, Name fällt auf die Kennung."""
        sicherung.passwort_setzen(self.ordner_a, "ganz-anderes-probe-wort")
        self.sync_a()
        sync.synchronisieren(self.b, self.ordner_b, self.ziel, PASSWORT)
        s = sync.stand(self.b, self.ordner_b, None)
        g = s["andere_geraete"][0]
        self.assertEqual((g["alt"], g["eigener_name"], g["erstellt"], g["kurz"]), (False, "", "", self.datei_a()[9:15]))
        self.assertEqual(len(s["andere_geraete"]), len(sync.zaehlen(sicherung.geraet_lesen(self.ordner_b))[0]))   # Zähler und Liste stimmig

    def test_kein_formatsprung_aeltere_leser_uebersehen_das_feld(self):
        """Der Leser bis 01.12.2026 (paket_lesen) liest nur „format“ und „saetze“: Er übersieht „angaben“; deshalb sprang FORMAT dafür nicht
        (es blieb 9; Format 10 kam erst mit den ignorierten Befunden von „Daten prüfen“)."""
        self.a.jahr_setzen(2033, None, [])                           # Anspruch nach Regel: Nur dann trägt die Datei das neueste Format
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "android", "HO_GERAET": "Fairphone 5"}):
            roh = sync.paket(self.a)
        d = json.loads(roh)
        self.assertEqual((d["format"], d["angaben"]["fassung"]), (sync.FORMAT, "android"))
        sync.paket_lesen(roh)

    def test_ungueltige_angaben_eines_anderen_geraets_werden_leer_die_datei_gilt(self):
        g = sicherung.geraet_lesen(self.ordner_a)
        self.a.tag_setzen(date(2033, 5, 2), 465, 0, "", "von A")
        for angaben in ({"name": "a\x00b", "fassung": "fremd", "modell": "x" * 500}, {"name": 5, "fassung": ["android"], "modell": None}, "kaputt",
                        *({"name": f"a{z}b", "fassung": "fremd", "modell": f"P{z}8"} for z in NAME_VERBOTEN_BEISPIELE)):
            with self.subTest(angaben=angaben):
                inhalt = {**json.loads(sync.paket(self.a)), "angaben": angaben}
                self.ziel.dateien[self.datei_a()] = sicherung.packen(json.dumps(inhalt).encode(), "abgleich", bytes.fromhex(g["schluessel"]),
                                                                     bytes.fromhex(g["salz"]), g["runden"], g["geraet"], "2026-11-20T08:00:00")
                r = sync.synchronisieren(self.b, self.ordner_b, self.ziel, PASSWORT)
                e = sync.stand(self.b, self.ordner_b, None)["andere_geraete"][0]
                self.assertTrue(r["ok"], r)
                self.assertEqual((e["eigener_name"], e["fassung"], e["modell"]), ("", "", ""))
        self.assertEqual([t.notiz for t in self.b.tage(2033)], ["von A"])

    def test_neuer_name_legt_die_datei_neu_ab_sonst_bleibt_sie(self):
        self.sync_a(HO_PLATTFORM="desktop")
        vorher = self.ziel.dateien[self.datei_a()]
        self.sync_a(HO_PLATTFORM="desktop")
        self.assertIs(self.ziel.dateien[self.datei_a()], vorher)          # ohne Änderung kein neuer Upload (keine Zeit in den Angaben)
        name_setzen(self.ordner_a, "Rechner Büro")
        self.sync_a(HO_PLATTFORM="desktop")
        self.assertIsNot(self.ziel.dateien[self.datei_a()], vorher)
        self.assertEqual(self.andere_von_b()[0]["eigener_name"], "Rechner Büro")

    def test_unveraenderte_datei_holt_fehlende_angaben_nach(self):
        self.sync_a(HO_PLATTFORM="android", HO_GERAET="Google Pixel 8")
        self.andere_von_b()
        sicherung.geraet_aendern(self.ordner_b, sync_geraete={})                    # Liste vergessen, Datei unverändert
        self.assertEqual(self.andere_von_b()[0]["modell"], "Google Pixel 8")

    def test_gemerkter_eintrag_einer_aelteren_app_holt_die_angaben_nach(self):
        """B lief mit der alten App, als A schon Angaben schrieb (gemerkt nur Stand und Version). Nach dem Update liest B die unveränderte Datei einmal neu."""
        self.sync_a(HO_PLATTFORM="android", HO_GERAET="Google Pixel 8")
        self.andere_von_b()
        alt = {k: {f: v[f] for f in ("erstellt", "app")} for k, v in sicherung.geraet_lesen(self.ordner_b)["sync_geraete"].items()}
        sicherung.geraet_aendern(self.ordner_b, sync_geraete=alt)
        self.assertEqual(self.andere_von_b()[0]["modell"], "Google Pixel 8")

    def test_dieses_geraet_kennt_eigenen_namen_fassung_und_modell(self):
        name_setzen(self.ordner_a, "Diensthandy")
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "android", "HO_GERAET": "Google Pixel 8"}):
            self.assertEqual(sync.eigene_angaben(sicherung.geraet_lesen(self.ordner_a)),
                             {"name": "Diensthandy", "fassung": "android", "modell": "Google Pixel 8"})


class NamePruefen(unittest.TestCase):
    """Prüft den eigenen Gerätenamen: Ränder und unsichtbare Zeichen weg, leer heißt Vorgabe, zu lang oder Steuerzeichen abgelehnt."""
    def setUp(self):
        """Legt einen leeren Datenordner an."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)

    def test_gueltig_ohne_raender_und_unsichtbare_zeichen(self):
        name_setzen(self.t.name, "  Dienst​handy ")
        self.assertEqual(sicherung.geraet_lesen(self.t.name)["geraet_name"], "Diensthandy")

    def test_leer_heisst_vorgabe(self):
        name_setzen(self.t.name, "Alt")
        name_setzen(self.t.name, "")
        self.assertEqual(sicherung.geraet_lesen(self.t.name)["geraet_name"], "")

    def test_zu_lang_steuerzeichen_und_kein_text_abgelehnt(self):
        for falsch in ("x" * (sync.GERAET_NAME_MAX + 1), "a\nb", "a\x00b", "a‮b", *(f"a{z}b" for z in NAME_VERBOTEN_BEISPIELE), 5, None, ["x"]):
            with self.subTest(name=falsch), self.assertRaises(sync.SyncFehler):
                name_setzen(self.t.name, falsch)
        self.assertEqual(sicherung.geraet_lesen(self.t.name)["geraet_name"], "")


class GeraetGrob(unittest.TestCase):
    """Prüft die grobe Gerätebezeichnung aus User-Agent und Umgebung."""
    def test_browser_und_system_aus_dem_user_agent(self):
        for ua, erwartet in ((SAFARI_IPHONE, "Safari · iPhone"), (CHROME_ANDROID, "Chrome · Android"), (EDGE_WINDOWS, "Edge · Windows"),
                             (FIREFOX_LINUX, "Firefox · Linux"), (SAFARI_MAC, "Safari · Mac"), ("", ""), ("<script>", "")):
            with self.subTest(ua=ua):
                self.assertEqual(sync.geraet_aus_ua(ua), erwartet)

    def test_edge_mobil_heisst_edge(self):
        """Edge für Android (EdgA/) und iOS (EdgiOS/) enthält auch Chrome/ bzw. Safari/ und darf nicht so heißen."""
        android = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/130.0.0.0 Mobile Safari/537.36 EdgA/130.0.0.0"
        iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 EdgiOS/130.0.0.0 Mobile/15E148 Safari/605.1.15"
        self.assertEqual(sync.geraet_aus_ua(android), "Edge · Android")
        self.assertEqual(sync.geraet_aus_ua(iphone), "Edge · iPhone")

    def test_windows_app_heisst_windows(self):
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop", "HO_GERAET": ""}), mock.patch.object(sync.sys, "platform", "win32"):
            self.assertEqual(sync.eigenes_modell(), "Windows")

    def test_server_ohne_modell(self):
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "server", "HO_GERAET": ""}):
            self.assertEqual(sync.eigenes_modell(), "")

    def test_modell_aus_der_umgebung_bereinigt_und_begrenzt(self):
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "android", "HO_GERAET": "Pixel\x1f8 " + "x" * 100}):
            m = sync.eigenes_modell()
        self.assertLessEqual(len(m), sync.GERAET_NAME_MAX)
        self.assertNotIn("\x1f", m)


WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _laden(name, *pfad):
    """Lädt eine Start-Datei einer Hülle als eigenes Modul (ohne Chaquopy oder Pyodide)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(WURZEL, *pfad))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class GeraetBeimStart(unittest.TestCase):
    """Die Hüllen setzen HO_GERAET beim Start: Android aus Build (Hersteller und Modell), die Web-App aus dem User-Agent des Browsers."""

    def build(self, hersteller, modell):
        """Liefert einen Ersatz für das Java-Modul, dessen Build Hersteller und Modell meldet."""
        java = types.ModuleType("java")
        java.jclass = lambda name: types.SimpleNamespace(MANUFACTURER=hersteller, MODEL=modell) if name == "android.os.Build" else None
        return mock.patch.dict(sys.modules, {"java": java})

    def test_android_hersteller_und_modell(self):
        hs = _laden("handy_start_liste", "mobil", "android", "app", "src", "main", "python", "handy_start.py")
        for hersteller, modell, erwartet in (("Google", "Pixel 8", "Google Pixel 8"), ("samsung", "SM-S921B", "Samsung SM-S921B"),
                                             ("Fairphone", "Fairphone 5", "Fairphone 5"), ("", "", "")):
            with self.subTest(modell=modell), self.build(hersteller, modell):
                self.assertEqual(hs.geraet_modell(), erwartet)
        with mock.patch.dict(sys.modules, {"java": None}):
            self.assertEqual(hs.geraet_modell(), "")                 # ohne Chaquopy (Tests): leer

    def test_web_app_aus_dem_user_agent(self):
        ws = _laden("web_start_liste", "mobil", "web", "web_start.py")
        js = types.ModuleType("js")
        js.navigator = types.SimpleNamespace(userAgent=SAFARI_IPHONE)
        with mock.patch.dict(sys.modules, {"js": js}):
            self.assertEqual(ws.geraet_im_browser(), "Safari · iPhone")
        with mock.patch.dict(sys.modules, {"js": None}):
            self.assertEqual(ws.geraet_im_browser(), "")


class DemoGeraete(unittest.TestCase):
    """Dauerregel Demo: zufällig, fester Samen nur in Tests."""

    def test_zufaellig_ohne_eigene_fassung_in_gueltiger_form(self):
        gesehen = set()
        for samen in range(30):
            liste = demo.beispiel_geraete(random.Random(samen), "android", date(2031, 6, 18))
            self.assertTrue(1 <= len(liste) <= demo.BEISPIEL_GERAETE_MAX)
            for g in liste:
                self.assertNotEqual(g["fassung"], "android")
                self.assertIn(g["fassung"], sync.FASSUNGEN)
                self.assertTrue(sicherung.SYNC_NAME.fullmatch(g["name"]))
                self.assertEqual((g["kurz"], g["alt"], g["abgemeldet"], g["veraltet"]), (g["name"][9:15], False, False, False))
                self.assertTrue(g["erstellt"].startswith("2031-06-"))
                gesehen.add(g["fassung"])
        self.assertEqual(gesehen, set(sync.FASSUNGEN) - {"android"})

    def test_gleicher_samen_gleiche_liste(self):
        eins, zwei = (demo.beispiel_geraete(random.Random(4), "desktop", date(2031, 6, 18)) for _ in range(2))
        self.assertEqual(eins, zwei)

    def test_stand_zaehlt_wie_die_liste(self):
        """Sichtung 11.12.2026: Die Statuszeile nannte „4 Geräte · 0 andere Geräte gelesen“ neben drei Beispielgeräten. Der letzte erfolgreiche Lauf
        liest in der Demo die Beispielgeräte; ein fehlgeschlagener und gar keiner bleiben, wie sie sind."""
        andere = demo.beispiel_geraete(random.Random(4), "browser", date(2031, 6, 18))
        lauf = {"zeit": "2031-06-18T09:00:00", "ok": True, "fehler": "", "geraete": 0, "uebernommen": 2}
        st = demo.sync_stand({"letzter": lauf, "geraete_aktiv": 1, "auto": True}, andere)
        self.assertEqual((st["andere_geraete"], st["geraete_aktiv"], st["letzter"]["geraete"], st["letzter"]["uebernommen"], st["auto"]),
                         (andere, len(andere) + 1, len(andere), 2, True))
        self.assertEqual(lauf["geraete"], 0)                                   # der echte Stand bleibt unberührt
        fehl = {**lauf, "ok": False}
        self.assertEqual(demo.sync_stand({"letzter": fehl}, andere)["letzter"], fehl)
        self.assertIsNone(demo.sync_stand({"letzter": None}, andere)["letzter"])


if __name__ == "__main__":
    unittest.main()


class ListeInDerOberflaeche(unittest.TestCase):
    """syncGeraeteHtml (darstellung.js) und syncEigenesHtml (seiten/sync.js) in Node: fremde Angaben nur maskiert, Vorgabe-Name, ältere App, Namensfeld."""
    BOESE = '<img src=x onerror="a()">'

    def html(self, liste, eigenes=None):
        """Liefert das HTML der Geräteliste (über Node)."""
        from tests.test_gegen_geraete_2911 import node
        return node(f"syncGeraeteHtml({json.dumps(liste)}, 30, {json.dumps(eigenes)})")

    def geraet(self, **werte):
        """Liefert einen Eintrag der Geräteliste, einzelne Felder überschreibbar."""
        return {"name": "abgleich-d4e5f60000000000.zsich", "kurz": "d4e5f6", "erstellt": "2026-11-18T08:30:00", "app": "", "abgemeldet": False,
                "veraltet": False, "eigener_name": "", "fassung": "android", "modell": "Google Pixel 8", "alt": False, **werte}

    def test_fremder_name_und_modell_nur_maskiert(self):
        html = self.html([self.geraet(eigener_name=self.BOESE, modell=self.BOESE)])
        html = re.sub(r"data-arg='[^']*'", "", html)          # data-arg maskiert das echte kl (grundlage.js) selbst, der Stellvertreter hier nicht
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)

    def test_ohne_eigenen_namen_die_vorgabe(self):
        self.assertIn("<b>Android-App · Google Pixel 8</b>", self.html([self.geraet()]))

    def test_knopf_nennt_name_und_kennung(self):
        """Nach einer Neuinstallation haben zwei Geräte oft denselben Vorgabe-Namen: Knopf und Rückfrage nennen dazu die Kennung."""
        html = self.html([self.geraet()])
        self.assertIn('aria-label="Android-App · Google Pixel 8 (d4e5f6) entfernen"', html)
        self.assertIn('"abgleich-d4e5f60000000000.zsich","Android-App · Google Pixel 8","d4e5f6"', html)

    def test_dieses_geraet_ohne_doppelte_klammer(self):
        """Der Server heißt schon „Server (Docker)“: Das Kennzeichen steht mit Punkt statt in einer zweiten Klammer."""
        e = {"name": "abgleich-0123456789abcdef.zsich", "kurz": "012345", "eigener_name": "", "fassung": "server", "modell": "", "name_max": 40}
        html = self.html([], e)
        self.assertIn("<b>Server (Docker) · dieses Gerät</b>", html)
        self.assertNotIn("(dieses Gerät)", html)

    def test_demo_ohne_namensfeld_und_ohne_entfernen(self):
        """Im Demo-Modus lehnt der Server beides ab; die Beispielliste zeigt darum weder das Namensfeld noch „Gerät entfernen“."""
        from tests.test_gegen_geraete_2911 import node
        e = {"name": "abgleich-0123456789abcdef.zsich", "kurz": "012345", "eigener_name": "Echter Name", "fassung": "desktop", "modell": "Windows", "name_max": 40}
        html = node(f"syncGeraeteHtml([{json.dumps(self.geraet())}], 30, {json.dumps(e)})", "DEMO = {aktiv: true};")
        for weg in ("sync-geraet-name", "syncGeraetName", "syncGeraetEntfernen", "Gerät entfernen"):
            with self.subTest(weg):
                self.assertNotIn(weg, html)
        self.assertIn("Android-App · Google Pixel 8", html)

    def test_rueckfrage_und_meldung_ohne_doppeltes_geraet(self):
        """Der Anzeigename ist oft schon „Gerät …“ (ältere App, Ersatzname): Rückfrage und Meldung setzen kein zweites „Gerät“ davor."""
        from tests.test_gegen_geraete_2911 import node, webtext
        r = node("F", "var F = []; var frage = async t => (F.push(t), false);"
                      "syncGeraetEntfernen('abgleich-3a7a240000000000.zsich', 'Gerät mit älterer App-Version', '3a7a24');")
        self.assertTrue(r[0].startswith("„Gerät mit älterer App-Version“ (Kennung 3a7a24) entfernen?\n\nNur seine Sync-Datei"), r)
        self.assertIn("`„${anzeige}“ (Kennung ${kurz}) entfernt. Deine Einträge bleiben.`", webtext.lesen("seiten/sync.js"))

    def test_aeltere_app(self):
        html = self.html([self.geraet(alt=True, fassung="", modell="")])
        self.assertIn("<b>Gerät mit älterer App-Version</b>", html)
        self.assertIn("Kennung d4e5f6", html)

    def test_namensfeld_dieses_geraets_mit_grenze_und_vorgabe(self):
        e = {"name": "abgleich-0123456789abcdef.zsich", "kurz": "012345", "eigener_name": self.BOESE, "fassung": "desktop", "modell": "Windows", "name_max": 40}
        html = self.html([], e)
        self.assertIn('maxlength="40"', html)
        self.assertIn("ohne Namen: Windows-App · Windows", html)     # Vorgabe im Etikett, nicht als Platzhalter (der sprengte bei 200 % Schrift das Feld)
        self.assertNotIn("placeholder=", html)
        self.assertIn('<div id="sync-name-meldung" role="status"></div>', html)
        self.assertNotIn("<img", html)


class GeraeteAlsListe(unittest.TestCase):
    """D30: Jedes Gerät ist eine Listenzeile (.zeile mit Linie, die letzte ohne), Knopf unter dem Text (Platz bei 375 px)."""
    html, geraet = ListeInDerOberflaeche.html, ListeInDerOberflaeche.geraet

    def test_jedes_geraet_eine_zeile(self):
        """Andere Geräte und dieses Gerät stehen je in einer .zeile.sync-eintrag, der Knopf „Gerät entfernen“ in derselben Zeile."""
        e = {"name": "abgleich-0123456789abcdef.zsich", "kurz": "012345", "eigener_name": "", "fassung": "server", "modell": "", "name_max": 40}
        html = self.html([self.geraet(), self.geraet(kurz="a1b2c3")], e)
        self.assertEqual(html.count('<div class="zeile sync-eintrag">'), 3)
        self.assertRegex(html, r'<div class="zeile sync-eintrag"><p class="sync-geraet">.*?</p>\s*<div class="knoepfe"><button[^>]*>Gerät entfernen</button></div></div>')

    def test_handys_als_zeilen(self):
        """Verbundene Handys an der Oberflächen-Freigabe folgen demselben Muster."""
        from tests.test_gegen_geraete_2911 import node
        h = {"id": "x1", "name": "iPhone", "seit": "2026-11-18T08:30:00", "zuletzt": "2026-11-19T08:30:00"}
        from tests import webtext
        handys = webtext.block(webtext.lesen("darstellung.js"), "function syncHandysHtml(")
        self.assertEqual(node(f"syncHandysHtml([{json.dumps(h)}])", handys).count('<div class="zeile sync-eintrag">'), 1)

    def test_css_zeile_mit_knopf_darunter(self):
        """Text und Knopf brechen in der Zeile um; der Name darf umbrechen (.zeile b ist sonst nowrap)."""
        css = re.sub(r"\s+", "", open(os.path.join(os.path.dirname(__file__), "..", "app", "web", "seiten", "sync.css"), encoding="utf-8").read())
        self.assertIn(".sync-eintrag{flex-wrap:wrap", css)
        self.assertIn(".sync-eintrag>.sync-geraetb{white-space:normal}", css)


class DemoJetztNeutral(unittest.TestCase):
    """D37: „Jetzt synchronisieren“ im Demo-Modus ist kein Fehler: neutraler Hinweis statt roter Meldung, ohne Anfrage an den Dienst."""

    def test_hinweis_statt_fehler(self):
        """syncJetzt zeigt im Demo-Modus SYNC_DEMO als p.hinweis und fragt den Dienst nicht."""
        from tests import webtext
        from tests.testhilfen import node_json
        js = webtext.lesen("seiten/sync.js")
        demo = re.search(r"^const SYNC_DEMO = .*$", js, re.M)[0]
        prog = "\n".join([demo, 'const DEMO = {aktiv: true}, PLATTFORM = "server", EIGEN = false, box = {innerHTML: ""}, $ = () => box; let gesendet = 0, SYNC_PW_FUEHRUNG = "";',
                          "const syncSenden = () => { gesendet++; };", re.search(r"^function syncDemoHinweis\(.*$", js, re.M)[0], webtext.block(js, "async function syncJetzt("),
                          "syncJetzt().then(() => console.log(JSON.stringify([box.innerHTML, gesendet])));"])
        html, gesendet = node_json(prog)
        self.assertEqual(gesendet, 0)
        self.assertTrue(html.startswith('<p class="hinweis">Im Demo-Modus wird nichts synchronisiert.'), html)
        self.assertNotIn("fehler", html)
