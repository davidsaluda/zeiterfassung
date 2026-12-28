# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 12 Android (Punkte 2 bis 6): Quelltext-Eigenschaften der Hülle (Kill mit offenem Speichern-Dialog, Kurzbefehle, Zurück,
Drehen, Dateien) und Wiederherstellen kaputter, leerer, fremder und zu großer Dateien an der Route (JSON-Kopf, Origin, Fehler ohne Echo).
Der Rechenkern bleibt unberührt.
Doppelter Tipp: kein Fehler, der Kern lehnt die zweite Buchung ab (stempel.py), am Emulator wurde einmal gebucht; der Test dazu entfiel."""
import base64
import http.client
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vorlage  # noqa: E402
from test_android_update_0812 import _java  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _rumpf  # noqa: E402

FALSCH_PRAEFIX = "mist-marke"


class ProzessKill(unittest.TestCase):
    """Punkt 3: Android beendet den Prozess mit offenem Speichern-Dialog oder wartendem Kurzbefehl."""

    def setUp(self):
        """Liest MainActivity."""
        self.haupt = _java("MainActivity.java")

    def test_zustand_wird_gesichert_und_beim_neubau_gelesen(self):
        """Beide Merker laufen durch onSaveInstanceState und onCreate; der Kurzbefehl nur als feste Konstante (nie Text von außen)."""
        self.assertRegex(self.haupt, r"putString\(ZU_SPEICHERN, zuSpeichern\)")
        self.assertRegex(self.haupt, r"putString\(KURZBEFEHL_OFFEN, kurzbefehlOffen\)")
        self.assertRegex(self.haupt, r"festerKurzbefehl\(zustand\.getString\(KURZBEFEHL_OFFEN\)\)")

    def test_kurzbefehl_wird_vor_dem_aufruf_geleert(self):
        """Genau einmal je gemerktem Kurzbefehl: das Feld ist null, bevor JavaScript läuft (sonst bucht ein Neuaufbau doppelt)."""
        rumpf = _rumpf(self.haupt, "private void kurzbefehlAusfuehren()")
        self.assertLess(rumpf.index("kurzbefehlOffen = null"), rumpf.index("evaluateJavascript"))

    def test_alter_kurzbefehl_bucht_nicht(self):
        """Der Zeitpunkt des Tipps übersteht das Prozessende; nach der Frist steht ein Hinweis da, statt die Zeit der Rückkehr zu buchen."""
        rumpf = _rumpf(self.haupt, "private void kurzbefehlAusfuehren()")
        self.assertRegex(self.haupt, r"putLong\(KURZBEFEHL_ZEIT, kurzbefehlZeit\)")
        self.assertRegex(self.haupt, r"kurzbefehlZeit = zustand\.getLong\(KURZBEFEHL_ZEIT\)")
        self.assertIn("kurzbefehlZeit = System.currentTimeMillis()", _rumpf(self.haupt, "private void kurzbefehlMerken(Intent i)"))
        self.assertLess(rumpf.index("KURZBEFEHL_FRIST_MS"), rumpf.index("evaluateJavascript"))
        self.assertLess(rumpf.index("kurzbefehl_zu_alt"), rumpf.index("return;", rumpf.index("KURZBEFEHL_FRIST_MS")))

    def test_kurzbefehl_nur_aus_fester_liste_und_nicht_aus_den_letzten_apps(self):
        """Wiederholt aus den Letzten Apps (FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) bucht nie noch einmal."""
        rumpf = _rumpf(self.haupt, "private void kurzbefehlMerken(Intent i)")
        self.assertIn("FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY", rumpf)
        self.assertIn("festerKurzbefehl(wert)", rumpf)

    def test_kurzbefehl_wartet_bis_die_seite_steht(self):
        """Vor dem Laden der Seite wird nichts ausgeführt, der Wert bleibt gemerkt."""
        rumpf = _rumpf(self.haupt, "private void kurzbefehlAusfuehren()")
        self.assertRegex(rumpf, r"kurzbefehlOffen == null \|\| !seiteGeladen")


class Dateien(unittest.TestCase):
    """Punkt 5: Auswahl abgebrochen, zu große Dateien, Speicher voll."""

    def setUp(self):
        """Liest MainActivity und Wolke."""
        self.haupt = _java("MainActivity.java")
        self.wolke = _java("Wolke.java")

    def test_abgebrochene_dateiauswahl_antwortet_dem_webview_mit_null(self):
        """RESULT_CANCELED ergibt uri == null, und der Rückruf bekommt trotzdem eine Antwort (sonst hängt der nächste Datei-Knopf)."""
        rumpf = _rumpf(self.haupt, "protected void onActivityResult(")
        self.assertRegex(rumpf, r"ergebnis == RESULT_OK && daten != null \? daten\.getData\(\) : null")
        self.assertRegex(rumpf, r"dateiwahl\.onReceiveValue\(uri == null \? null : new Uri\[\]\{uri\}\);\s*dateiwahl = null;")

    def test_kopieren_bricht_bei_zu_grossem_strom_ab(self):
        """Die Grenze gilt je Strom, auch bei vielen kleinen Lesungen."""
        rumpf = _rumpf(self.haupt, "static void kopieren(InputStream ein, OutputStream aus, long grenze)")
        self.assertRegex(rumpf, r"gesamt > grenze[\s\S]*throw new IOException")

    def test_ordnergrenze_gleich_der_des_kerns(self):
        """MAX_DATEI der Hülle entspricht MAX_DATEI in sicherung.py (Gegenprobe nach Durchgang 12: beide hängen sonst auseinander)."""
        from daten import sicherung
        treffer = re.search(r"MAX_DATEI = (\d+)L \* 1024 \* 1024", self.wolke)
        self.assertIsNotNone(treffer)
        hülle = int(treffer.group(1)) * 1024 * 1024
        self.assertGreaterEqual(hülle, sicherung.MAX_DATEI)
        self.assertLess(hülle - sicherung.MAX_DATEI, 2 * 1024 * 1024)

    def test_speichern_raeumt_bei_fehler_die_halbe_zieldatei_auf(self):
        """Speicher voll beim Schreiben: die angelegte, leere Zieldatei wird entfernt (zielAufraeumen) statt als 0-Byte-Datei zu bleiben."""
        rumpf = _rumpf(self.haupt, "private void speichern(String quelle, Uri ziel)")
        self.assertIn("zielAufraeumen", rumpf)
        self.assertRegex(rumpf, r"catch \(IOException \| InterruptedException \| RuntimeException")


class ZurueckUndDrehen(unittest.TestCase):
    """Punkt 6: Zurück, Wischgeste, Drehen, Hell/Dunkel."""

    def setUp(self):
        """Liest MainActivity und Manifest."""
        self.haupt = _java("MainActivity.java")
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")

    def test_drehen_und_hell_dunkel_bauen_die_activity_nicht_neu(self):
        """Offene Eingaben und Dienst bleiben: orientation, screenSize, uiMode, fontScale stehen in configChanges."""
        felder = re.search(r'android:configChanges="([^"]+)"', self.manifest).group(1).split("|")
        for pflicht in ("orientation", "screenSize", "screenLayout", "uiMode", "fontScale", "smallestScreenSize", "density"):
            self.assertIn(pflicht, felder)

    def test_zurueck_ohne_webview_gehoert_android(self):
        """kannZurueck() ist ohne WebView falsch, nie eine NullPointerException (Renderer-Absturz, Meldung)."""
        rumpf = _rumpf(self.haupt, "private boolean kannZurueck()")
        self.assertRegex(rumpf, r"web == null")

    def test_zurueck_beide_wege_gehen_ueber_denselben_schritt(self):
        """Android 12 (onBackPressed) und 13+ (OnBackInvokedCallback) gehen beide nur zurück, wenn kannZurueck() wahr ist."""
        self.assertRegex(_rumpf(self.haupt, "public void onBackPressed()"), r"if \(kannZurueck\(\)\)[\s\S]*seiteZurueck\(\)[\s\S]*super\.onBackPressed\(\)")
        self.assertRegex(_rumpf(self.haupt, "private void zurueckAktualisieren()"), r"if \(kannZurueck\(\)\) \{\s*seiteZurueck\(\);")

    def test_nacht_wechsel_ohne_aenderung_macht_nichts(self):
        """Nur bei geänderter Nachtmaske werden die Fensterwerte neu gesetzt (kein Flackern beim Drehen)."""
        rumpf = _rumpf(self.haupt, "public void onConfigurationChanged(Configuration neu)")
        self.assertRegex(rumpf, r"if \(nacht == fensterNacht\) \{\s*return;")


class PendingIntents(unittest.TestCase):
    """Punkt 4: Widget und Benachrichtigung."""

    def test_alle_pendingintents_unveraenderbar(self):
        """Kein PendingIntent ohne FLAG_IMMUTABLE (Android 12+ verlangt es, und eine fremde App könnte sonst die Buchung umbiegen)."""
        for name in ("Widget.java", "Uhrmeldung.java", "Erinnerung.java"):
            text = _java(name)
            for treffer in re.finditer(r"PendingIntent\.get\w+\([^;]*;", text):
                with self.subTest(datei=name, stelle=treffer.group(0)[:50]):
                    self.assertIn("FLAG_IMMUTABLE", treffer.group(0))

    def test_widget_knoepfe_haben_eigene_request_codes(self):
        """Der Request-Code ist die Knopf-Kennung: zwei Knöpfe mit gleichem Code mit FLAG_UPDATE_CURRENT überschrieben einander."""
        text = _java("Widget.java")
        self.assertRegex(text, r"PendingIntent\.getActivity\(c, code, i, PendingIntent\.FLAG_IMMUTABLE \| PendingIntent\.FLAG_UPDATE_CURRENT\)")
        self.assertRegex(text, r"kurzbefehl\(c, id, kurzbefehl\)")


class WiederherstellenDateien(unittest.TestCase):
    """Punkt 5: Wiederherstellen einer leeren, kaputten, fremden und sehr großen Datei; Schutzköpfe; Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Dienst mit leerer Wegwerf-Datenbank."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def roh(self, daten, kopf=None):
        """POST /api/sicherung/wiederherstellen mit rohem Inhalt; liefert Status und Inhalt."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request("POST", "/api/sicherung/wiederherstellen", body=daten, headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def senden(self, daten):
        """Schickt {bestaetigt, daten} als JSON; liefert Status und Inhalt."""
        return self.roh(json.dumps({"bestaetigt": True, "daten": daten}).encode())

    def pruefen(self, status_inhalt, marke=FALSCH_PRAEFIX):
        """Erwartet 400 ohne Interna und ohne Echo der Eingabe."""
        status, inhalt = status_inhalt
        self.assertEqual(status, 400, inhalt[:200])
        for intern in (marke.encode(), b"Traceback", b"sqlite3", b".py", b"File \""):
            self.assertNotIn(intern, inhalt)

    def test_leere_datei(self):
        self.pruefen(self.senden(""))

    def test_kaputte_datei_ohne_echo(self):
        self.pruefen(self.senden(base64.b64encode((FALSCH_PRAEFIX + " kein Sqlite").encode()).decode()))

    def test_fremde_sqlite_datei(self):
        """Eine echte SQLite-Datei fremder Herkunft (andere Tabellen) wird abgelehnt, nichts überschrieben."""
        import sqlite3
        import tempfile
        pfad = os.path.join(tempfile.mkdtemp(), "fremd.db")
        k = sqlite3.connect(pfad)
        k.execute("CREATE TABLE " + FALSCH_PRAEFIX.replace("-", "_") + " (a INTEGER)")
        k.commit()
        k.close()
        with open(pfad, "rb") as f:
            daten = base64.b64encode(f.read()).decode()
        self.pruefen(self.senden(daten), FALSCH_PRAEFIX.replace("-", "_"))

    def test_ohne_bestaetigung_und_ohne_json_kopf_und_fremde_herkunft(self):
        """Ohne „bestaetigt“ 400, ohne JSON-Kopf und von fremder Seite 403 oder 415 (nichts geschrieben)."""
        s, _ = self.roh(json.dumps({"daten": "QQ=="}).encode())
        self.assertEqual(s, 400)
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "https://boese.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                s, _ = self.roh(json.dumps({"bestaetigt": True, "daten": "QQ=="}).encode(), kopf)
                self.assertIn(s, (403, 415))

    def test_riesige_datei_wird_abgewiesen_ohne_absturz(self):
        """Über der Grenze von 8 MB (Eingaben) kommt eine klare Ablehnung (400, 413), nie 500; der Dienst antwortet danach noch."""
        gross = base64.b64encode(b"\0" * (9 * 1024 * 1024)).decode()
        s, inhalt = self.senden(gross)
        self.assertIn(s, (400, 413), inhalt[:200])
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/version")
        self.assertLess(c.getresponse().status, 500)
        c.close()


if __name__ == "__main__":
    unittest.main()
