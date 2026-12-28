# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Volle OpenSSL-Prüfung der Android-App (werkzeuge/pruefen/openssl_voll.py, Prüfcode mobil/android/app/src/emulator/python/emulator_pruefung.py):
Der Prüfcode läuft hier am Rechner mit dem OpenSSL des Rechners (Trockenlauf), die Gegenstellen sind echte Attrappen auf 127.0.0.1 mit Wegwerf-Zertifikaten.
Geprüft wird auch, dass jede Gegenprobe wirklich anschlägt (falsches Ergebnis wird zum Befund) und dass der Einstieg nur im Emulator-Bau liegt.
Ohne das Kommando „openssl“ entfallen die Fälle mit Zertifikaten; in der Kopie für andere fehlen Werkzeuge und Emulator-Quellen, dort entfällt alles."""
import base64
import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMULATOR = os.path.join(WURZEL, "mobil", "android", "app", "src", "emulator")
VOLL = os.path.join(WURZEL, "werkzeuge", "pruefen", "openssl_voll.py")
QUELLPROJEKT = os.path.isfile(VOLL) and os.path.isdir(EMULATOR)
NUR_QUELLE = "nur im Quellprojekt (Werkzeuge und Emulator-Quellen kommen nicht in die Kopie)"
sys.path.insert(0, os.path.join(WURZEL, "app"))


def voll_laden():
    """Lädt openssl_voll.py (und mit ihm emulator_pruefung.py) frisch aus dem Projektordner."""
    spec = importlib.util.spec_from_file_location("openssl_voll_test", VOLL)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class Vektoren(unittest.TestCase):
    """Die festen Werte der Prüfung: Die bekannten Werte aus den RFC stimmen mit dem Rechner überein (sonst wäre schon der Auftrag falsch)."""

    @classmethod
    def setUpClass(cls):
        """Lädt das Werkzeug einmal."""
        cls.v = voll_laden()

    def test_pbkdf2_rfc_werte_stimmen_mit_dem_rechner(self):
        """Jeder Fall des Auftrags ist das, was hashlib (OpenSSL des Rechners) rechnet."""
        for f in self.v.pbkdf2_vektoren():
            self.assertEqual(hashlib.pbkdf2_hmac("sha256", f["passwort"].encode(), bytes.fromhex(f["salz"]), f["runden"], f["laenge"]).hex(), f["erwartet"], f)

    def test_pbkdf2_hat_die_rfc_werte_und_die_runden_der_app(self):
        """RFC 7914 (1 und 80000 Runden) und die Rundenzahl der Sicherungen sind dabei."""
        runden = [f["runden"] for f in self.v.pbkdf2_vektoren()]
        self.assertEqual(runden[:2], [1, 80000])
        self.assertEqual(runden[2], self.v.sicherung.RUNDEN)

    def test_aesgcm_nist_fall_14(self):
        """NIST-Testfall 14: Der feste Wert ergibt sich auch aus der Verschlüsselung des Rechners."""
        f = self.v.aesgcm_vektoren()[0]
        self.assertEqual(self.v.aes.verschluesseln(*(bytes.fromhex(f[k]) for k in ("schluessel", "einmal", "klar", "kopf"))).hex(), f["erwartet"])

    def test_ed25519_fallliste(self):
        """Zwei gültige RFC-Fälle, vier ungültige (Signatur und Nachricht verändert, fremde Signatur, fremder Schlüssel); der Rechner urteilt gleich."""
        faelle = self.v.ed25519_vektoren()
        self.assertEqual([f["erwartet"] for f in faelle], [True, True, False, False, False, False])
        for f in faelle:
            self.assertEqual(self.v.signatur.pruefen(*(bytes.fromhex(f[k]) for k in ("schluessel", "sig", "nachricht"))), f["erwartet"], f["name"])


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class Auswertung(unittest.TestCase):
    """auswerten und seine Teile: Jede Abweichung wird ein Befund (Gegenproben mit erfundenen Ergebnissen, ohne Netz)."""

    @classmethod
    def setUpClass(cls):
        """Lädt das Werkzeug und baut eine Sicherung des Rechners."""
        cls.v = voll_laden()
        cls.sich = cls.v.sicherung_vom_rechner("Test-Passwort-ä-1")

    def _auftrag(self):
        """Ein Auftrag nur mit dem Sicherungsteil."""
        return {"sicherung": self.sich}

    def test_sicherung_des_geraets_wird_gelesen(self):
        """Eine gültige Datei mit denselben Nutzdaten ist ohne Befund."""
        ergebnis = {"sicherung_datei": self.sich["datei"]}
        self.assertEqual(self.v.sicherung_vom_geraet_pruefen(self._auftrag(), ergebnis), [])

    def test_fehlende_sicherung_ist_befund(self):
        """Ohne Datei des Geräts: Befund."""
        self.assertTrue(self.v.sicherung_vom_geraet_pruefen(self._auftrag(), {}))

    def test_andere_nutzdaten_sind_befund(self):
        """Eine Datei mit anderen Daten (gleiches Passwort) wird erkannt."""
        v = self.v
        salz = bytes(16)
        andere = v.sicherung.packen(b"anderes", "sqlite", v.sicherung.schluessel_ableiten(self.sich["passwort"], salz), salz)
        ergebnis = {"sicherung_datei": base64.b64encode(andere).decode()}
        self.assertTrue(any("anders" in b for b in v.sicherung_vom_geraet_pruefen(self._auftrag(), ergebnis)))

    def test_beschaedigte_sicherung_ist_befund(self):
        """Ein verändertes Byte: am Rechner nicht lesbar -> Befund."""
        roh = bytearray(base64.b64decode(self.sich["datei"]))
        roh[-1] ^= 1
        ergebnis = {"sicherung_datei": base64.b64encode(bytes(roh)).decode()}
        self.assertTrue(any("nicht lesbar" in b for b in self.v.sicherung_vom_geraet_pruefen(self._auftrag(), ergebnis)))

    def test_bibliotheken_vergleich_mit_der_apk(self):
        """Gleiche SHA-256 wie in der APK: kein Befund; andere Datei oder fehlende: Befund; ohne APK (Trockenlauf) wird nichts verglichen."""
        v = self.v
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, ignore_errors=True)
        apk = os.path.join(ordner, "a.apk")
        inhalt = {"libcrypto_python.so": b"crypto", "libssl_python.so": b"ssl"}
        with zipfile.ZipFile(apk, "w") as z:
            for n, d in inhalt.items():
                z.writestr(f"lib/x86_64/{n}", d)
        pfad = lambda n: f"/data/app/x/lib/x86_64/{n}"
        geladen = lambda d: {n: {"pfad": pfad(n), "sha256": hashlib.sha256(b).hexdigest()} for n, b in d.items()}
        self.assertEqual(v.bibliotheken_befunde({"bibliotheken": geladen(inhalt)}, apk), [])
        self.assertTrue(v.bibliotheken_befunde({"bibliotheken": geladen({**inhalt, "libcrypto_python.so": b"alt"})}, apk))
        self.assertTrue(v.bibliotheken_befunde({"bibliotheken": geladen({"libssl_python.so": b"ssl"})}, apk))
        self.assertEqual(v.bibliotheken_befunde({"bibliotheken": {}}, None), [])
        self.assertTrue(v.bibliotheken_befunde({"bibliotheken": {}}, apk))
        with self.assertRaises(v.PruefFehler):                              # keine APK am genannten Ort: nicht durchführbar statt „in Ordnung“
            v.bibliotheken_befunde({"bibliotheken": {}}, os.path.join(ordner, "gibt-es-nicht.apk"))


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class Einstieg(unittest.TestCase):
    """Der Einstieg im Gerät (laufen) und die Verdrahtung im Bau: nur Emulator-Bau, nur 127.0.0.1."""

    @classmethod
    def setUpClass(cls):
        """Lädt das Werkzeug (und damit den Prüfcode) einmal."""
        cls.v = voll_laden()

    def test_fremder_dienst_wird_abgewiesen(self):
        """Nur http://127.0.0.1:<Port>: jede andere Adresse ergibt einen Fehlertext, ohne dass eine Verbindung entsteht."""
        with mock.patch.object(self.v.emulator_pruefung, "_roh_senden", side_effect=AssertionError("Verbindung")) as sendet:
            for adresse in ("http://beispiel.test:80", "https://127.0.0.1:80", "http://127.0.0.1", "http://127.0.0.1:80/x", "http://localhost:80", ""):
                self.assertTrue(self.v.emulator_pruefung.laufen(adresse).startswith("FEHLER"), adresse)
        sendet.assert_not_called()

    def test_ein_absturz_einer_pruefung_wird_ein_befund(self):
        """Wirft eine Prüfung, bleiben die anderen und der Fehler steht als Befund im Ergebnis."""
        ep = self.v.emulator_pruefung
        self.assertEqual(ep._sicher("x", lambda: 1 / 0)[0]["ok"], False)
        self.assertIn("ZeroDivisionError", ep._sicher("x", lambda: 1 / 0)[0]["detail"])

    def test_einstieg_liegt_nur_im_emulator_bau(self):
        """build.gradle hängt src/emulator nur im Block „if (project.hasProperty("emulator"))“ an; src/main kennt weder Klasse noch Modul noch Instrumentation."""
        with open(os.path.join(WURZEL, "mobil", "android", "app", "build.gradle"), encoding="utf-8") as f:
            gradle = f.read()
        treffer = [m for m in re.finditer(r"src/emulator", gradle)]
        block = re.search(r'if \(project\.hasProperty\("emulator"\)\) \{\n(.*?)\n\}', gradle, re.S)
        self.assertTrue(block and treffer)
        self.assertTrue(all(block.start() < m.start() < block.end() for m in treffer if not gradle[:m.start()].rstrip().endswith("//") and "//" not in gradle[gradle.rfind("\n", 0, m.start()):m.start()]),
                        "src/emulator außerhalb des Blocks für -Pemulator")
        haupt = os.path.join(WURZEL, "mobil", "android", "app", "src", "main")
        for ordner, _, dateien in os.walk(haupt):
            for name in dateien:
                with open(os.path.join(ordner, name), encoding="utf-8", errors="ignore") as f:
                    text = f.read()
                for wort in ("EmulatorMessung", "emulator_pruefung", "<instrumentation"):
                    self.assertNotIn(wort, text, f"{name} kennt {wort}: Der Einstieg gehört nur in src/emulator")

    def test_manifest_des_emulator_baus_hat_nur_die_instrumentation(self):
        """Das Manifest der Emulator-Quellen fügt nur eine Instrumentation für die eigene App hinzu: keine Berechtigung, keine exportierte Komponente."""
        with open(os.path.join(EMULATOR, "AndroidManifest.xml"), encoding="utf-8") as f:
            text = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S)
        self.assertNotIn("uses-permission", text)
        self.assertNotIn("exported", text)
        self.assertEqual(re.findall(r"<(\w+)", text), ["manifest", "instrumentation"])
        self.assertIn('android:targetPackage="de.zeiterfassung.app"', text)

    def test_befehl_ist_in_pruef_emulator_verdrahtet(self):
        """Der Befehl „openssl-voll“ steht in der Beschreibung und im Ablauf von pruef_emulator.py."""
        with open(os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_emulator.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('bef == "openssl-voll"', text)
        self.assertIn("openssl-voll [APK]", text)


@unittest.skipUnless(QUELLPROJEKT and shutil.which("openssl"), "braucht das Kommando openssl für die Wegwerf-Zertifikate")
class Trockenlauf(unittest.TestCase):
    """Der ganze Lauf am Rechner: Zertifikate, TLS-Dienste, Ablage, Prüfcode, Auswertung. Dazu Gegenproben, die anschlagen müssen."""

    @classmethod
    def setUpClass(cls):
        """Baut einmal alles auf (Zertifikate, Dienste, Ablage mit Synchronisieren am Rechner) und rechnet den Prüfcode einmal."""
        cls.v = voll_laden()
        cls.ordner = tempfile.mkdtemp(prefix="openssl-voll-test-")
        cls.p = cls.v.Pruefung(cls.ordner)
        cls.befunde = cls.p.lokal()

    @classmethod
    def tearDownClass(cls):
        """Hält die Dienste an und räumt auf."""
        cls.p.beenden()
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def test_alles_bestanden(self):
        """Der Prüfcode meldet keinen Befund, und alle geforderten Prüfungen sind im Ergebnis."""
        self.assertEqual(self.befunde, [])
        namen = {p["name"] for p in self.p.ergebnis["pruefungen"]}
        for gefordert in ("tls-gueltig", "tls-abgelaufen", "tls-falscher-name", "tls-unbekannte-ca", "sync-ok", "ed25519-fremde-signatur", "sicherung-falsches-passwort"):
            self.assertIn(gefordert, namen)

    def test_tls_gruende_sind_je_fall_der_richtige(self):
        """Jeder abgelehnte Fall nennt genau seinen Grund (abgelaufen 10, Name 62, Aussteller 20), nur der gültige wird angenommen."""
        detail = {p["name"]: p["detail"] for p in self.p.ergebnis["pruefungen"]}
        self.assertIn("angenommen", detail["tls-gueltig"])
        self.assertIn("verify_code 10", detail["tls-abgelaufen"])
        self.assertIn("verify_code 62", detail["tls-falscher-name"])
        self.assertIn("verify_code 20", detail["tls-unbekannte-ca"])

    def test_erwartung_gegenprobe_tls(self):
        """Erwartet der Auftrag für das gültige Zertifikat „abgelehnt“, ist es ein Befund: Die Prüfung vergleicht wirklich."""
        auftrag = copy.deepcopy(self.p.auftrag)
        auftrag["tls"]["faelle"][0]["erwartet"] = "abgelehnt"
        schlecht = [p["name"] for p in self.v.emulator_pruefung.pruefe_tls(auftrag) if not p["ok"]]
        self.assertEqual(schlecht, ["tls-gueltig"])

    def test_ohne_die_test_ca_wird_auch_das_gueltige_abgelehnt(self):
        """Die Test-CA steht nur im Auftrag: Ohne sie lehnt der Standard-Kontext jedes der vier Zertifikate ab (die Lockerung steckt nicht im Produkt)."""
        ep = self.v.emulator_pruefung
        for fall in self.p.auftrag["tls"]["faelle"]:
            self.assertEqual(ep._app_weg(fall["url"]), "abgelehnt", fall["name"])

    def test_gegenprobe_pbkdf2_und_ed25519(self):
        """Ein falscher erwarteter Wert ist ein Befund (PBKDF2), eine falsche Erwartung bei Ed25519 ebenso."""
        ep = self.v.emulator_pruefung
        auftrag = copy.deepcopy(self.p.auftrag)
        auftrag["pbkdf2"][0]["erwartet"] = "00" * 64
        auftrag["ed25519"][2]["erwartet"] = True
        self.assertEqual([p["ok"] for p in ep.pruefe_pbkdf2(auftrag)], [False, True, True])
        self.assertFalse(ep.pruefe_ed25519(auftrag)[3]["ok"])

    def test_sync_gegenprobe_tag_des_geraets_fehlt(self):
        """Hat der Rechner den Tag des Geräts nicht, ist das ein Befund (hier: ein Gerät, das nie hochgeladen hat)."""
        z = dict(self.p.ablage.TAG_GERAET, datum="2031-01-01")
        with mock.patch.object(self.p.ablage, "TAG_GERAET", z):
            self.assertTrue(self.p.ablage.tag_des_geraets_befund())

    def test_fehlendes_ergebnis_ist_befund(self):
        """Fehlt eine geforderte Prüfung im Ergebnis, nennt auswerten das."""
        ergebnis = copy.deepcopy(self.p.ergebnis)
        ergebnis["pruefungen"] = [p for p in ergebnis["pruefungen"] if p["name"] != "tls-abgelaufen"]
        self.assertTrue(any("tls-abgelaufen" in b for b in self.v.auswerten(self.p.auftrag, ergebnis, self.p.ablage, None)))

    def test_auftrag_traegt_keinen_schluessel(self):
        """Im Auftrag stehen nur Zertifikat der Test-CA und Adressen: kein privater Schlüssel."""
        text = json.dumps(self.p.auftrag)
        self.assertNotIn("PRIVATE KEY", text)
        self.assertIn("BEGIN CERTIFICATE", text)


if __name__ == "__main__":
    unittest.main()
