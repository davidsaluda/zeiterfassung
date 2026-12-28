# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 7 (27.12.2026) zur Android-Hülle, Thema Störungen und Missbrauch: Wiederherstellen mit beschädigten, abgeschnittenen, leeren,
fremden und zu großen Dateien und falschem Passwort (Daten bleiben gleich, Meldung ohne Echo und ohne Pfad), nach außen erreichbare Bestandteile
des Manifests, Synchronisieren bei halb ankommender Datei und beendetem Dienst (kein halber Stand, keine doppelten Tage). Alle Daten sind erfunden."""
import base64
import errno
import os
import re
import sqlite3
import tempfile
import threading
import unittest
import unittest.mock

import pruefdaten
import server
from daten import sicherung
from tests import testhilfen
from tests.speicherziel import TestZiel
from tests.vorlage import SERVER_TAKT

PASSWORT = "Nur-ein-Test-2034"
FALSCH = "Falsch-Geheim-4711"
STATUS_FEHLER_EINGABE = 400
STATUS_ZU_GROSS = 413
STATUS_NICHT_ERREICHBAR = 503
GRENZE_BYTES = 8 * 1024 * 1024
ZEICHEN_INTERN = re.compile(r"Traceback|File \"|\.py|[A-Za-z]:\\|/tmp/|sqlite3\.|OSError|Errno")


def _b64(roh: bytes) -> str:
    """Base64-Text der Bytes, wie es die Dateiauswahl der Oberfläche schickt."""
    return base64.b64encode(roh).decode()


class _Dienst(unittest.TestCase):
    """Server mit Prüfdatensatz in der Fassung „android“ und einem Ziel im Speicher; Hilfen für Anfragen und den Stand der Tage."""

    @classmethod
    def setUpClass(cls):
        """Senkt die Schlüssel-Runden, startet den Server und legt das Passwort der Sicherung fest."""
        cls.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        os.environ["HO_PLATTFORM"] = "android"
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        pruefdaten.befuellen(cls.db)
        cls.ziel = TestZiel("drive")
        cls.httpd.RequestHandlerClass.handy_ziel = cls.ziel
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.js("POST", "/api/handysicherung/passwort", {"passwort": PASSWORT})

    @classmethod
    def tearDownClass(cls):
        """Stellt Runden und Umgebung wieder her und schließt den Server."""
        sicherung.RUNDEN = cls.runden
        os.environ.pop("HO_PLATTFORM", None)
        cls.httpd.shutdown()
        cls.httpd.server_close()

    @classmethod
    def js(cls, methode, pfad, daten=None):
        """JSON-Anfrage mit JSON-Kopf; Rückgabe (Status, Antwort)."""
        return testhilfen.json_anfrage(cls.port, methode, pfad, daten, timeout=30)

    def stand(self):
        """Alle Tage der Datenbank als Liste (zum Vergleich vorher/nachher)."""
        return repr(self.db.tage_alle())

    def gueltige_sicherung(self) -> bytes:
        """Eine gültige verschlüsselte Sicherung des Prüfdatensatzes (über die Route angelegt)."""
        s, _ = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual(s, 200)
        return self.ziel.lesen(sorted(self.ziel.namen())[-1])


class WiederherstellenMitKaputtenDateien(_Dienst):
    """Handysicherung: jede unbrauchbare Datei ergibt 400, die Daten bleiben gleich, die Meldung enthält nichts Internes und nicht das Passwort."""

    def kaputte(self):
        """Erfundene unbrauchbare Dateien: (Name, Bytes)."""
        gut = self.gueltige_sicherung()
        gedreht = bytearray(gut)
        gedreht[len(gedreht) // 2] ^= 0xFF
        return [("leer-fast", b"\x00"), ("abgeschnitten-kurz", gut[:20]), ("abgeschnitten-halb", gut[:len(gut) // 2]),
                ("ein-bit-gedreht", bytes(gedreht)), ("fremd-text", b"Dies ist keine Sicherung" * 10),
                ("fremd-sqlite", b"SQLite format 3\x00" + os.urandom(4000)), ("zufall", os.urandom(5000))]

    def test_jede_kaputte_datei_aendert_nichts(self):
        vorher = self.stand()
        for name, roh in self.kaputte():
            with self.subTest(name):
                s, d = self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": _b64(roh), "passwort": PASSWORT})
                self.assertEqual(s, STATUS_FEHLER_EINGABE)
                self.assertNotRegex(d["fehler"], ZEICHEN_INTERN)
                self.assertNotIn(PASSWORT, d["fehler"])
                self.assertEqual(self.stand(), vorher)
        self.assertEqual(self.js("GET", "/api/konfig")[0], 200)

    def test_pruefen_lehnt_kopfschaeden_gleich_ab(self):
        """„pruefen“ liest nur den Kopf (Absicht, server.py); Schäden im Inhalt zeigt erst das Wiederherstellen (oben geprüft)."""
        for name, roh in self.kaputte():
            if name in ("abgeschnitten-halb", "ein-bit-gedreht"):
                continue
            with self.subTest(name):
                s, _ = self.js("POST", "/api/handysicherung/wiederherstellen", {"pruefen": True, "daten": _b64(roh), "passwort": PASSWORT})
                self.assertEqual(s, STATUS_FEHLER_EINGABE)

    def test_falsches_passwort_ohne_echo(self):
        gut = self.gueltige_sicherung()
        vorher = self.stand()
        s, d = self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": _b64(gut), "passwort": FALSCH})
        self.assertEqual(s, STATUS_FEHLER_EINGABE)
        self.assertNotIn(FALSCH, d["fehler"])
        self.assertNotRegex(d["fehler"], ZEICHEN_INTERN)
        self.assertEqual(self.stand(), vorher)

    def test_leere_oder_fehlende_daten(self):
        for daten in ("", None, 5, ["x"], "!!!kein-base64!!!"):
            with self.subTest(daten=daten):
                s, d = self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": daten, "passwort": PASSWORT})
                self.assertEqual(s, STATUS_FEHLER_EINGABE)
                self.assertNotRegex(d["fehler"], ZEICHEN_INTERN)

    def test_zu_gross(self):
        vorher = self.stand()
        riesig = _b64(b"\x00" * (GRENZE_BYTES + 1024))
        s, _ = self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": riesig, "passwort": PASSWORT})
        self.assertEqual(s, STATUS_ZU_GROSS)
        self.assertEqual(self.stand(), vorher)

    def test_ohne_bestaetigung_nichts(self):
        gut = self.gueltige_sicherung()
        s, _ = self.js("POST", "/api/handysicherung/wiederherstellen", {"daten": _b64(gut), "passwort": PASSWORT})
        self.assertEqual(s, STATUS_FEHLER_EINGABE)


class WiederherstellenDateiDb(_Dienst):
    """Wiederherstellen aus einer unverschlüsselten .db (Umzug): beschädigte, leere und fremde Dateien ändern nichts."""

    def test_kaputte_db_dateien(self):
        vorher = self.stand()
        pfad = os.path.join(tempfile.mkdtemp(), "gut.db")
        con = sqlite3.connect(pfad)
        con.execute("create table t(a)")
        con.commit()
        con.close()
        with open(pfad, "rb") as f:
            klein = f.read()
        for name, roh in [("leer", b"\x00"), ("text", b"hallo" * 100), ("abgeschnitten", klein[:100]), ("fremde-sqlite", klein)]:
            with self.subTest(name):
                s, d = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": _b64(roh)})
                self.assertIn(s, (STATUS_FEHLER_EINGABE, STATUS_ZU_GROSS))
                self.assertNotRegex(d["fehler"], ZEICHEN_INTERN)
                self.assertEqual(self.stand(), vorher)
        self.assertEqual(self.js("GET", "/api/konfig")[0], 200)


class ManifestNachAussen(unittest.TestCase):
    """Nach außen erreichbar ist nur die Hauptaktivität; alles andere ist nicht exportiert, Rechte bleiben die festen."""

    ERLAUBTE_RECHTE = {"INTERNET", "ACCESS_LOCAL_NETWORK", "CAMERA", "POST_NOTIFICATIONS", "RECEIVE_BOOT_COMPLETED",
                       "REQUEST_INSTALL_PACKAGES", "UPDATE_PACKAGES_WITHOUT_USER_ACTION", "SCHEDULE_EXACT_ALARM"}

    def setUp(self):
        """Liest das Manifest ohne Kommentare."""
        text = testhilfen.quelle_lesen("mobil", "android", "app", "src", "main", "AndroidManifest.xml")
        self.xml = re.sub(r"<!--.*?-->", "", text, flags=re.S)

    def test_nur_main_activity_exportiert(self):
        for tag in re.findall(r"<(?:activity|activity-alias|receiver|provider|service)\b[^>]*>", self.xml):
            name = re.search(r'android:name="([^"]+)"', tag).group(1)
            exportiert = 'android:exported="true"' in tag
            self.assertEqual(exportiert, name == ".MainActivity", f"{name}: {tag}")

    def test_jede_komponente_nennt_exported(self):
        for tag in re.findall(r"<(?:activity|activity-alias|receiver|provider|service)\b[^>]*>", self.xml):
            self.assertIn("android:exported=", tag)

    def test_nur_feste_rechte(self):
        rechte = set(re.findall(r'uses-permission android:name="android\.permission\.([A-Z_]+)"', self.xml))
        self.assertEqual(rechte, self.ERLAUBTE_RECHTE)

    def test_main_activity_nimmt_nur_start_an(self):
        block = re.search(r"<activity\b.*?</activity>", self.xml, re.S).group(0)
        self.assertEqual(re.findall(r'<action android:name="([^"]+)"', block), ["android.intent.action.MAIN"])


class SynchronisierenBeiStoerung(_Dienst):
    """Halb ankommende Datei, kein Ziel und volles Ziel: kein halber Stand, keine doppelten Tage, danach wieder gut."""

    def setUp(self):
        """Ziel ohne Störung und ohne alte Dateien."""
        self.ziel.stoerung = None
        self.ziel.dateien.clear()

    def tearDown(self):
        """Ziel ohne Störung."""
        self.ziel.stoerung = None

    def test_stoerungen_dann_wieder_gut(self):
        vorher = self.stand()
        for art in ("halb", "weg", "voll"):
            with self.subTest(art):
                self.ziel.stoerung = art
                s, d = self.js("POST", "/api/abgleich/jetzt", {})
                self.assertIn(s, (STATUS_FEHLER_EINGABE, STATUS_NICHT_ERREICHBAR, 200))
                self.assertNotRegex(str(d.get("fehler", "")), ZEICHEN_INTERN)
                self.assertEqual(self.stand(), vorher)
        self.ziel.stoerung = None
        s, d = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual(s, 200, d)
        self.assertEqual(self.stand(), vorher)                      # keine doppelten Tage
        s2, _ = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual(s2, 200)
        self.assertEqual(self.stand(), vorher)

    def test_halbe_datei_im_ziel_wird_nicht_uebernommen(self):
        self.js("POST", "/api/abgleich/jetzt", {})
        namen = self.ziel.sync_namen()
        self.assertTrue(namen)
        self.ziel.dateien[namen[0]] = self.ziel.dateien[namen[0]][:len(self.ziel.dateien[namen[0]]) // 2]
        vorher = self.stand()
        self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual(self.stand(), vorher)
        self.assertEqual(self.js("GET", "/api/konfig")[0], 200)


if __name__ == "__main__":
    unittest.main()
