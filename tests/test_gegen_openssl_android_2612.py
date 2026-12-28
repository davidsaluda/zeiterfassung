# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Unabhängige Gegentests zu tasks/auftrag-openssl-android.md (OpenSSL 3.5.10 in der Android-Fassung).
Sie prüfen den Auftrag, nicht die Bauweise: die Bau-Quellen (mobil/android, werkzeuge/bauen) werden als Text gelesen, die Archive nur als Bytes
(tarfile.extractfile, nichts wird entpackt oder ausgeführt). Kein Netz, keine echte Datenbank. Rot sind sie, solange das Bauteam fehlt (siehe ROT)."""
import glob
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import unittest
from urllib.parse import urlsplit

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)

VERSION = "3.5.10"
ALTE_VERSION = "3.5.9"
TAG = "openssl-3.5.10-0"
QUELLE_HOSTS = ("github.com", "raw.githubusercontent.com")   # Rezept des eigenen Baus kommt von raw.githubusercontent.com (Eingaben des Bauwerkzeugs)
QUELLE_PFAD = "beeware/cpython-android-source-deps"
SUMMEN = {"aarch64": "f187d0a7830efac13f5d92db58604ccb29d2b51fb772497f18007bcc9b7c4bf9",
          "x86_64": "7eda286e48dda7d147fd3ec5b55b99f4854fb912c85b0d13500fe9818ca243a4"}     # amtliche Archive (Rückweg, später die von 3.5.11)
# Archive des eigenen Baus (3.5.10 plus die zwei Korrekturen, 26.12.2026): sie stehen fest im Bau
EIGENE_SUMMEN = {"aarch64": "853bc857948c198d3a7918cb2a035d99660e78a0cd13a9b692a9c76671b3e6e3",
                 "x86_64": "4a43b17613109aa3bd9416e8ef6288bd5044b1af5dc57799f98b2c112e8ea636"}
ABIS = ("arm64-v8a", "x86_64")
BIBLIOTHEKEN = ("libssl_python.so", "libcrypto_python.so")
OFFENE_CVES = ("CVE-2026-120664", "CVE-2026-95690")
ARCHIVE = os.path.join(os.path.splitdrive(WURZEL)[0] + os.sep, "ClaudeTemp", "pruefungen", "openssl-android", "laden")   # Ablage des Prüfers, nie im Git
BAU_ENDUNGEN = (".gradle", ".py", ".kts", ".json", ".properties")
# Doku, die laut Auftrag nachzuziehen ist, und dort nicht mehr als aktuelle Android-Fassung 3.5.9 nennen darf
DOKU_ANDROID = ("DRITTLIZENZEN.md", "app/web/lizenzen/DRITTLIZENZEN.md", "mobil/README.md")


def _lesen(*teile: str) -> str:
    """Textdatei des Repos (UTF-8)."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def _baustein(name: str) -> dict:
    """Eintrag name aus werkzeuge/bauen/versionen.json."""
    liste = json.loads(_lesen("werkzeuge", "bauen", "versionen.json"))["bausteine"]
    return next(b for b in liste if b["name"] == name)


def _bauquellen() -> dict:
    """Alle Bau-Quelltexte, die den Austausch tragen könnten: Pfad -> Text (ohne build-Ordner und ohne Tests)."""
    gefunden = {}
    for wurzel in ("mobil/android", "werkzeuge/bauen"):
        for ordner, unter, dateien in os.walk(os.path.join(WURZEL, wurzel)):
            unter[:] = [u for u in unter if u not in ("build", ".gradle", "__pycache__")]
            for name in dateien:
                if name.endswith(BAU_ENDUNGEN) and name != "versionen.json":
                    pfad = os.path.join(ordner, name)
                    with open(pfad, encoding="utf-8", errors="replace") as f:
                        gefunden[os.path.relpath(pfad, WURZEL)] = f.read()
    return gefunden


def _austausch_quellen() -> dict:
    """Die Bau-Quelltexte, die den OpenSSL-Austausch für Android beschreiben (nennen den Tag oder die Ablage)."""
    return {p: t for p, t in _bauquellen().items() if TAG in t or QUELLE_PFAD in t}


def _archiv(arch: str, version: str) -> str:
    """Pfad des vorbereiteten Archivs der Ablage (Chaquopy-Vorarbeit)."""
    return f"{ARCHIVE}/openssl-{version}-0-{arch}-linux-android.tar.gz"


def _lib_bytes(archiv: str, name: str) -> bytes:
    """Bytes einer Bibliothek aus dem Archiv; nur gelesen, nie entpackt oder ausgeführt."""
    with tarfile.open(archiv) as t:
        namen = t.getnames()
        innen = next(n for n in namen if n.endswith("lib/" + name))
        return t.extractfile(innen).read()


class ArchivVorarbeit(unittest.TestCase):
    """Die geladenen Archive sind die im Auftrag genannten (fremde Daten, nur gelesen). Grün, solange die Archive liegen."""

    def setUp(self):
        """Ohne die Archive der Ablage entfallen die Prüfungen."""
        if not os.path.isdir(ARCHIVE):
            self.skipTest("Archive der Vorarbeit liegen nicht auf diesem Rechner")

    def test_summe_der_archive(self):
        for arch, soll in SUMMEN.items():
            with self.subTest(arch):
                with open(_archiv(arch, VERSION), "rb") as f:
                    self.assertEqual(hashlib.sha256(f.read()).hexdigest(), soll)

    def test_beide_bibliotheken_tragen_3510_nicht_359(self):
        for arch in SUMMEN:
            for name in BIBLIOTHEKEN:
                with self.subTest(f"{arch} {name}"):
                    roh = _lib_bytes(_archiv(arch, VERSION), name)
                    versionen = set(re.findall(rb"OpenSSL (3\.\d+\.\d+) ", roh))
                    if name == "libcrypto_python.so":
                        self.assertIn(VERSION.encode(), versionen)
                    self.assertNotIn(ALTE_VERSION.encode(), versionen)

    def test_16_kib_seiten_arm64(self):
        """LOAD-Abschnitte von arm64 sind auf 16 KiB ausgerichtet (Auftrag: 16-KiB-Seiten)."""
        roh = _lib_bytes(_archiv("aarch64", VERSION), "libcrypto_python.so")
        zahl = int.from_bytes(roh[0x38:0x3A], "little")
        pht = int.from_bytes(roh[0x20:0x28], "little")
        ausrichtungen = []
        for i in range(zahl):
            kopf = pht + i * 56
            if int.from_bytes(roh[kopf:kopf + 4], "little") == 1:   # PT_LOAD
                ausrichtungen.append(int.from_bytes(roh[kopf + 48:kopf + 56], "little"))
        self.assertTrue(ausrichtungen)
        self.assertTrue(all(a % 16384 == 0 for a in ausrichtungen), ausrichtungen)


class BauAustausch(unittest.TestCase):
    """ROT bis das Bauteam den Austausch einbaut: feste Summen, beide Architekturen, Abbruch statt stillem Rückfall."""

    def setUp(self):
        """Quelltexte des Austauschs im Bau sammeln."""
        self.quellen = _austausch_quellen()
        self.text = "\n".join(self.quellen.values())

    def test_austausch_ist_im_bau_vorhanden(self):
        self.assertTrue(self.quellen, f"kein Bau-Quelltext nennt {TAG} oder {QUELLE_PFAD}")

    def test_quelle_ist_die_feste_ablage_mit_tag(self):
        self.assertIn(QUELLE_PFAD, self.text)
        self.assertIn(TAG, self.text)
        for treffer in re.findall(r"https?://[^\s\"'`)>]+", self.text):
            if QUELLE_PFAD in treffer:
                self.assertEqual(urlsplit(treffer).scheme, "https")
                self.assertIn(urlsplit(treffer).hostname, QUELLE_HOSTS)

    def test_feste_sha256_je_architektur(self):
        for arch, summe in EIGENE_SUMMEN.items():
            with self.subTest(arch):
                self.assertIn(summe, self.text)

    def test_beide_abis_und_beide_bibliotheken(self):
        for abi in ABIS:
            self.assertIn(abi, self.text)
        for name in BIBLIOTHEKEN:
            self.assertIn(name, self.text)

    def test_kein_stiller_rueckfall_auf_359(self):
        self.assertTrue(self.quellen, "kein Austausch im Bau, nichts zu prüfen")
        # 3.5.9 darf als ersetzte Fassung in Text stehen, nie als Tag, Archiv oder feste Fassung
        self.assertNotIn("openssl-" + ALTE_VERSION, self.text)
        self.assertNotIn('OPENSSL = "' + ALTE_VERSION, self.text)

    def test_abbruch_bei_falscher_summe_fehlender_datei_unveraendert(self):
        """Der Bau bricht ab (GradleException oder sys.exit), und der Text nennt Summe, fehlende Datei und unveränderte Bibliothek."""
        self.assertRegex(self.text, r"GradleException|sys\.exit|raise ")
        klein = self.text.lower()
        for stichwort in ("sha-256", "fehlt", "unver"):
            self.assertIn(stichwort, klein, stichwort)

    def test_abbruch_wenn_chaquopy_gleich_oder_neuer(self):
        """Wie bei Windows (openssl_nicht_aelter): Bringt Chaquopy dieselbe oder eine neuere Fassung, bricht der Bau mit Hinweis auf den Ersatz ab."""
        klein = self.text.lower()
        self.assertTrue("ersatz" in klein and "streichen" in klein, "Hinweis, den Ersatz zu streichen, fehlt")

    def test_symbole_werden_entfernt_wie_bei_chaquopy(self):
        self.assertRegex(self.text.lower(), r"strip|symbol")

    def test_ohne_netz_klare_meldung_statt_stillem_ausfall(self):
        """Bau ohne Netz: die Ablage unter build (wie build/openssl-<Version> bei Windows) wird gesucht, sonst klare Meldung mit Quelle."""
        self.assertRegex(self.text, r"build[/\\\"' ,]+\s*\+?\s*[\"']?openssl|openssl-android")

    def test_kein_zweiter_chaquopy_stand_im_gradle(self):
        """Chaquopy, Python-Reihe, SQLite, targetSdk und minSdk bleiben unverändert (Auftrag)."""
        gradle = _lesen("mobil", "android", "app", "build.gradle")
        self.assertIn('version = "3.15"', gradle)
        self.assertRegex(gradle, r"minSdk\s+\d+")
        self.assertRegex(gradle, r"targetSdk\s+\d+")


@unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", "versionen.json")), "Bauwerkzeuge nur im Quellprojekt")
class VersionenListe(unittest.TestCase):
    """versionen.json und Prüfwerkzeug nach dem Auftrag (ROT bis nachgezogen)."""

    def test_openssl_android_steht_auf_3510(self):
        self.assertEqual(_baustein("openssl-android")["version"], VERSION)

    def test_die_zwei_cves_gelten_als_behoben_durch_den_eigenen_bau(self):
        """Seit dem eigenen Bau (26.12.2026) wartet nichts mehr: „eigener_bau“ nennt die zwei CVEs und die Prüfsummen der vier Bibliotheken."""
        eintrag = _baustein("openssl-android")
        self.assertNotIn("wartet", eintrag)
        self.assertEqual(tuple(eintrag["eigener_bau"]["behoben"]), OFFENE_CVES)
        self.assertEqual(len(eintrag["eigener_bau"]["summen"]), 4)

    def test_quelle_ist_die_neue_ablage_und_erlaubt(self):
        from werkzeuge.pruefen import versionen_pruefen as vp
        eintrag = _baustein("openssl-android")
        adresse = urlsplit(eintrag["quelle"]["url"])
        self.assertEqual(adresse.scheme, "https")
        self.assertIn(adresse.hostname, vp.ERLAUBTE_HOSTS)
        self.assertIn(QUELLE_PFAD, eintrag["quelle"]["url"])

    def test_mitgeliefert_von_nicht_mehr_nur_chaquopy(self):
        eintrag = _baustein("openssl-android")
        self.assertNotEqual(eintrag.get("mitgeliefert_von"), "Chaquopy")

    def test_chaquopy_hat_von_hand_hinweis_auf_den_ersatz(self):
        von_hand = _baustein("chaquopy")["von_hand"]
        self.assertIn("openssl", von_hand.lower())
        self.assertTrue("ersatz" in von_hand.lower() or "streichen" in von_hand.lower(), von_hand)

    def test_fundstellen_stimmen_mit_den_dateien_ueberein(self):
        """Jede Fundstelle von openssl-android mit {v} = Version kommt in ihrer Datei vor."""
        eintrag = _baustein("openssl-android")
        for stelle in eintrag["fundstellen"]:
            with self.subTest(stelle["datei"]):
                self.assertIn(stelle["muster"].replace("{v}", eintrag["version"]), _lesen(*stelle["datei"].split("/")))

    def test_jede_quelle_bleibt_auf_erlaubtem_host_mit_https(self):
        """Gilt für alle Bausteine: das Prüfwerkzeug darf nur ERLAUBTE_HOSTS ansprechen."""
        from werkzeuge.pruefen import versionen_pruefen as vp
        for b in json.loads(_lesen("werkzeuge", "bauen", "versionen.json"))["bausteine"]:
            url = b.get("quelle", {}).get("url")
            if url:
                with self.subTest(b["name"]):
                    adresse = urlsplit(url)
                    self.assertEqual(adresse.scheme, "https")
                    self.assertIn(adresse.hostname, vp.ERLAUBTE_HOSTS)


class DokuNachgezogen(unittest.TestCase):
    """Alle Erwähnungen nennen für Android nicht mehr 3.5.9 (ROT bis nachgezogen)."""

    def test_drittlizenzen_beide_gleich_und_android_zeile_3510(self):
        a, b = _lesen("DRITTLIZENZEN.md"), _lesen("app", "web", "lizenzen", "DRITTLIZENZEN.md")
        for text in (a, b):
            zeile = next(z for z in text.splitlines() if z.startswith("| OpenSSL (libcrypto, libssl) |"))
            self.assertIn(f"| {VERSION} |", zeile)
            self.assertIn("beeware/cpython-android-source-deps", zeile)

    def test_keine_alte_fassung_in_der_android_doku(self):
        for datei in DOKU_ANDROID:
            for nr, zeile in enumerate(_lesen(*datei.split("/")).splitlines(), 1):
                if ALTE_VERSION in zeile and "OpenSSL" in zeile and "Chaquopy" not in zeile:
                    self.fail(f"{datei}:{nr} nennt noch OpenSSL {ALTE_VERSION}: {zeile[:120]}")

    def test_mobil_readme_nennt_ersatz_und_summenpruefung(self):
        text = _lesen("mobil", "README.md").lower()
        self.assertIn("openssl", text)
        self.assertIn("sha-256", text)
        self.assertIn(QUELLE_PFAD, text)

    def test_alte_wartet_regel_ist_nicht_mehr_in_den_tests(self):
        """test_openssl_android_wartet_weiter verlangt 3.5.9 und mitgeliefert_von=Chaquopy: muss mit dem Auftrag angepasst sein."""
        text = _lesen("tests", "test_gegen_ze_bausteine_0912.py")
        self.assertNotIn('OPENSSL_ANDROID = "3.5.9"', text)


class SchutzregelnBleiben(unittest.TestCase):
    """Grün jetzt und danach: der Austausch darf die Schutzregeln der App nicht berühren."""

    def test_app_laedt_nichts_aus_der_neuen_ablage(self):
        """Die Ablage ist nur Bauquelle: kein Laufzeitcode in app/ nennt sie (keine Verbindung nach außen)."""
        for ordner, _u, dateien in os.walk(os.path.join(WURZEL, "app")):
            if os.sep + "web" + os.sep + "lizenzen" in ordner + os.sep:
                continue
            for name in dateien:
                if name.endswith((".py", ".js")):
                    with open(os.path.join(ordner, name), encoding="utf-8", errors="replace") as f:
                        self.assertNotIn("cpython-android-source-deps", f.read(), name)

    def test_selbsttest_und_feste_orte_der_signatur_bleiben(self):
        text = _lesen("app", "daten", "signatur.py")
        self.assertIn("libcrypto", text)
        self.assertRegex(text, r"(?i)selbsttest")

    def test_keine_bibliothek_der_fremden_ablage_im_repo(self):
        """Fremde Binärdateien gehören nie ins Git (nur Ablage unter build)."""
        treffer = [p for p in glob.glob(os.path.join(WURZEL, "**", "lib*_python.so"), recursive=True) if os.sep + "build" + os.sep not in p]
        self.assertEqual(treffer, [])

    def test_keine_zugangsdaten_oder_heimnetz_in_den_bauquellen(self):
        for pfad, text in _bauquellen().items():
            with self.subTest(pfad):
                self.assertNotRegex(text, r"\b(?:192\.168|10\.\d+\.\d+)\.\d+\.?\d*\b")


if __name__ == "__main__":
    unittest.main()
