# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu CVE-2026-120664 und CVE-2026-95690 (OpenSSL 3.5.10 plus zwei Korrekturen, eigener Bau, 26.12.2026): Die Bausteine-Prüfung muss die zwei
Lücken nur dann als geschlossen erkennen, wenn die Prüfsumme des eigenen Baus passt; andere und neue Meldungen bleiben, die Fassung bleibt 3.5.10,
die festen Summen der DLLs und Bibliotheken sind die des eigenen Baus, die Warteliste nennt die zwei Lücken nicht mehr, falsche Angaben sind berichtigt.
Schnittstelle: Ein Baustein trägt ``eigener_bau`` = {"behoben": [CVE...], "datei": Pfad, "summen": [SHA-256...]}; ``vp.sicherheit(baustein, holen, wurzel)``
schließt die Lücken nur, wenn alle Summen im Text der Datei stehen (die Summen im Bauwerkzeug sind die eingesetzten).
Alles mit erfundenen Daten, ohne Netz; nur im Quellprojekt, weil Werkzeuge und Versionsliste nicht in die Kopie für andere kommen."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUELLPROJEKT = os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", "versionen.json"))
NUR_QUELLE = "nur im Quellprojekt (Versionsliste und Bauwerkzeuge kommen nicht in die Kopie)"
CVES = ["CVE-2026-120664", "CVE-2026-95690"]
NEUE_CVE = "CVE-2026-777777"
ALT_CRYPTO = "2e9c9fc7863e9eeb8bc5a75b6e149425fe89e55bd6215928daeedba495baa01a"      # amtliche 3.5.10 (python/cpython-bin-deps)
ALT_SSL = "bb341d208efc9bd568ee39200c7fe590057a4ffc08f1553978e11cd740e0caa9"
ALT_ANDROID_CRYPTO = {"arm64-v8a": "627733e5549b966c9db4311e0bbfaeed1fb8c0615bc28008546976d87c9a53d3",
                      "x86_64": "2c8fbb8c8c3d6fd475e418b3508266a2e755f4e1c18c1245a3cb207d8ebc1012"}
EIGEN = ["a" * 64, "b" * 64]
BAU_DATEI = "bau.py"
SEITE = ("<h3>CVE-2026-120664</h3><li>from 3.5.0 before 3.5.11</li><li>from 3.0.0 before 3.0.20</li>"
         "<h3>CVE-2026-95690</h3><li>from 3.5.0 before 3.5.11</li>"
         f"<h3>{NEUE_CVE}</h3><li>from 3.5.0 before 3.5.12</li>")


def lesen(*teile) -> str:
    """Eine Textdatei des Projekts als Text (UTF-8)."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def modul(name: str, pfad: str):
    """Lädt ein Werkzeug frisch aus dem Projektordner (werkzeuge liegt nicht auf dem Suchpfad der Tests)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(WURZEL, pfad))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def baustein(**mehr) -> dict:
    """OpenSSL-Baustein wie in versionen.json (3.5.10 mit Schwachstellenliste), standardmäßig mit eigenem Bau und seinen Summen."""
    b = {"name": "openssl-windows", "version": "3.5.10", "fassungen": ["windows"], "fundstellen": [],
         "quelle": {"art": "openssl", "url": "https://openssl-library.org/source/", "reihe": "3.5",
                    "sicherheit": "https://openssl-library.org/news/vulnerabilities/"},
         "eigener_bau": {"behoben": list(CVES), "datei": BAU_DATEI, "summen": list(EIGEN)}}
    b.update(mehr)
    return b


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class GeschlossenNurPerPruefsumme(unittest.TestCase):
    """Die zwei Lücken gelten nur mit passender Summe als geschlossen, nie pauschal; alles andere bleibt sichtbar."""

    @classmethod
    def setUpClass(cls):
        """Lädt die Bausteine-Prüfung."""
        cls.vp = modul("versionen_pruefen_gegen_2612", "werkzeuge/pruefen/versionen_pruefen.py")

    def melden(self, b, summen_in_datei=None):
        """Meldungen der Prüfung zu b mit der Schwachstellenliste SEITE; summen_in_datei steht als Text in der Bau-Datei (None: Datei fehlt)."""
        with tempfile.TemporaryDirectory() as wurzel:
            if summen_in_datei is not None:
                with open(os.path.join(wurzel, BAU_DATEI), "w", encoding="utf-8") as f:
                    f.write("\n".join(summen_in_datei))
            return self.vp.sicherheit(b, lambda url: SEITE, wurzel)

    def test_amtliche_3_5_10_bleibt_betroffen(self):
        """Ohne eigenen Bau (unverändertes Verhalten): 3.5.10 trifft beide Lücken und die neue Meldung."""
        b = baustein()
        del b["eigener_bau"]
        self.assertEqual(self.melden(b), sorted(CVES + [NEUE_CVE]))

    def test_eigener_bau_mit_passender_summe_schliesst_genau_die_zwei(self):
        """Passen alle Summen, entfallen genau die zwei Lücken; die neue Meldung bleibt."""
        self.assertEqual(self.melden(baustein(), EIGEN), [NEUE_CVE])

    def test_eine_falsche_summe_schliesst_nichts(self):
        """Weicht schon eine DLL ab (etwa die amtliche 3.5.10 neben dem eigenen Bau), bleiben beide Lücken."""
        for gebaut in ([EIGEN[0], ALT_SSL], [ALT_CRYPTO, EIGEN[1]]):
            with self.subTest(gebaut=gebaut):
                self.assertEqual(self.melden(baustein(), gebaut), sorted(CVES + [NEUE_CVE]))

    def test_fehlende_summe_schliesst_nichts(self):
        """Fehlt eine eingesetzte Datei oder liegt keine Summe vor (0 Dateien), gilt nichts als geschlossen."""
        for gebaut in (None, [], [EIGEN[0]]):
            with self.subTest(gebaut=gebaut):
                self.assertEqual(self.melden(baustein(), gebaut), sorted(CVES + [NEUE_CVE]))

    def test_keine_pauschale_ausnahme(self):
        """Ein eigener Bau ohne Summen oder ohne Liste der Lücken schließt nichts, auch wenn die Fassung stimmt."""
        for eigen in ({"behoben": list(CVES), "datei": BAU_DATEI, "summen": []}, {"behoben": [], "datei": BAU_DATEI, "summen": list(EIGEN)}, {}, {"behoben": list(CVES), "datei": BAU_DATEI}):
            with self.subTest(eigen=eigen):
                self.assertEqual(self.melden(baustein(eigener_bau=eigen), EIGEN), sorted(CVES + [NEUE_CVE]))

    def test_schliesst_keine_dritte_meldung(self):
        """Steht eine neue Meldung in „behebt“ ohne Beleg im Bau zu sein, gilt sie nur, wenn der Bau sie nennt; unbekannte CVE bleiben."""
        b = baustein(eigener_bau={"behoben": [CVES[0]], "datei": BAU_DATEI, "summen": list(EIGEN)})
        self.assertEqual(self.melden(b, EIGEN), sorted([CVES[1], NEUE_CVE]))

    def test_neuere_fassung_unberuehrt(self):
        """Fassung 3.5.11 (amtlich) ist von keiner der zwei Lücken betroffen, die neue Meldung gilt weiter."""
        b = baustein(version="3.5.11")
        del b["eigener_bau"]
        self.assertEqual(self.melden(b), [NEUE_CVE])

    def test_grenze_bereich_3_5_11_ist_nicht_betroffen(self):
        """Grenzfall „before 3.5.11“: 3.5.11 liegt außerhalb, 3.5.10 innerhalb (Bereich halboffen)."""
        self.assertEqual(self.vp.openssl_treffer("3.5.11", SEITE), [NEUE_CVE])
        self.assertEqual(self.vp.openssl_treffer("3.5.10", SEITE), sorted(CVES + [NEUE_CVE]))


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class FesteSummenDesEigenenBaus(unittest.TestCase):
    """Die festen Summen im Bau sind die des eigenen Baus; die Ablage der amtlichen Dateien bleibt als Rückweg lesbar."""

    @classmethod
    def setUpClass(cls):
        """Lädt die Bauwerkzeuge."""
        cls.desktop = modul("desktop_bauen_gegen_2612", "werkzeuge/bauen/desktop_bauen.py")
        cls.android = modul("android_openssl_gegen_2612", "werkzeuge/bauen/android_openssl.py")

    def test_windows_summen_nicht_mehr_die_amtlichen(self):
        """libcrypto und libssl tragen neue Summen (64 Hex), nicht mehr die der amtlichen 3.5.10."""
        dlls = self.desktop.OPENSSL_DLLS
        self.assertEqual(set(dlls), {"libcrypto-3.dll", "libssl-3.dll"})
        for name, alt in (("libcrypto-3.dll", ALT_CRYPTO), ("libssl-3.dll", ALT_SSL)):
            self.assertRegex(dlls[name], r"^[0-9a-f]{64}$")
            self.assertNotEqual(dlls[name], alt, f"{name} noch die amtliche 3.5.10 ohne die zwei Korrekturen")

    def test_windows_ablage_neuer_ordner_alte_bleibt(self):
        """Die Ablage des eigenen Baus ist ein neuer Ordner unter build; build/openssl-3.5.10 bleibt als Rückweg Teil der Suche oder unberührt."""
        ablagen = [a.replace("\\", "/") for a in self.desktop.openssl_ablagen()]
        self.assertTrue(ablagen)
        self.assertNotIn("build/openssl-3.5.10", [a.rsplit("/build/", 1)[-1] if "/build/" in a else a for a in ablagen],
                         "der eigene Bau braucht einen eigenen Ordner, nicht die Ablage der amtlichen Dateien")

    def test_android_summen_nicht_mehr_die_amtlichen(self):
        """Die Summen der libcrypto_python.so je Architektur sind die des eigenen Baus."""
        for abi, alt in ALT_ANDROID_CRYPTO.items():
            neu = self.android.BIBLIOTHEKEN[abi]["libcrypto_python.so"]
            self.assertRegex(neu, r"^[0-9a-f]{64}$")
            self.assertNotEqual(neu, alt, f"{abi}: noch die amtliche 3.5.10")

    def test_android_beide_architekturen_und_beide_bibliotheken(self):
        """arm64-v8a und x86_64, je libcrypto_python.so und libssl_python.so, Archive je Architektur mit fester Summe."""
        self.assertEqual(set(self.android.ARCHIVE), {"arm64-v8a", "x86_64"})
        for abi in ("arm64-v8a", "x86_64"):
            self.assertEqual(set(self.android.BIBLIOTHEKEN[abi]), {"libcrypto_python.so", "libssl_python.so"})
            self.assertRegex(self.android.ARCHIVE[abi][1], r"^[0-9a-f]{64}$")

    def test_fassung_bleibt_3_5_10(self):
        """Ein Bau aus 3.5.10 plus Korrekturen meldet sich als 3.5.10 (solange 3.5.11 nicht amtlich ist); Fassung in beiden Werkzeugen gleich."""
        self.assertEqual(self.desktop.OPENSSL, self.android.OPENSSL)
        self.assertRegex(self.desktop.OPENSSL, r"^3\.5\.\d+$")


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class VersionslisteUndDoku(unittest.TestCase):
    """Warteliste, falsche Angabe zu 3.5.11 und Bauanleitung."""

    def bausteine(self):
        """Die Bausteine aus versionen.json nach Name."""
        daten = json.loads(lesen("werkzeuge", "bauen", "versionen.json"))
        liste = daten["bausteine"] if isinstance(daten, dict) and "bausteine" in daten else daten
        return {b["name"]: b for b in liste}

    def test_warteliste_nennt_die_zwei_luecken_nicht_mehr(self):
        """openssl-windows und openssl-android warten nicht mehr auf 3.5.11; die CVEs stehen in „eigener_bau“ (oder gar nicht in „wartet“)."""
        for name in ("openssl-windows", "openssl-android"):
            b = self.bausteine()[name]
            text = json.dumps(b.get("wartet", {}), ensure_ascii=False)
            for cve in CVES:
                self.assertNotIn(cve, text, f"{name}: {cve} steht noch auf der Warteliste")
            self.assertTrue(b.get("eigener_bau"), f"{name}: der eigene Bau fehlt in versionen.json")
            self.assertEqual(sorted(b["eigener_bau"]["behoben"]), CVES)
            self.assertTrue(b["eigener_bau"]["summen"], f"{name}: keine Summen")
            for summe in b["eigener_bau"]["summen"]:
                self.assertRegex(summe, r"^[0-9a-f]{64}$")

    def test_summen_in_liste_gleich_summen_im_bau(self):
        """Die Summen der Windows-DLLs in versionen.json sind genau OPENSSL_DLLS (eine Wahrheit, nie zwei Stände)."""
        desktop = modul("desktop_bauen_gegen_2612b", "werkzeuge/bauen/desktop_bauen.py")
        self.assertEqual(sorted(self.bausteine()["openssl-windows"]["eigener_bau"]["summen"]), sorted(desktop.OPENSSL_DLLS.values()))

    def test_falsche_angabe_3_5_11_veroeffentlicht_berichtigt(self):
        """„3.5.11, veröffentlicht 22.12.2026“ steht nirgends mehr als Tatsache (am 22.12. erschienen nur Meldungen und Korrekturen)."""
        for datei in (("OPTIMIERUNG.md",), ("ENTWICKLER.md",), ("README.md",), ("DESKTOP.md",), ("mobil", "README.md"),
                      ("werkzeuge", "bauen", "versionen.json")):
            text = lesen(*datei)
            self.assertNotRegex(text, r"(?<!„)3\.5\.11,? (ist )?veröffentlicht", "/".join(datei))
            self.assertNotRegex(text, r"(?<!„)3\.5\.11[^\n]{0,40}22\.12\.2026[^\n]{0,20}veröffentlicht", "/".join(datei))

    def test_bauanleitung_im_repo_ohne_gebaute_dateien(self):
        """Ein wiederholbares Bauskript für OpenSSL liegt in werkzeuge/bauen (neben android_openssl.py), nennt beide Lücken und keine DLL im Git."""
        ordner = os.path.join(WURZEL, "werkzeuge", "bauen")
        skripte = [n for n in os.listdir(ordner) if "openssl" in n.lower() and n != "android_openssl.py"]
        self.assertTrue(skripte, "kein Bauskript für OpenSSL in werkzeuge/bauen")
        gesamt = " ".join(lesen("werkzeuge", "bauen", n) for n in skripte if n.endswith((".py", ".sh", ".ps1", ".md")))
        for cve in CVES:
            self.assertIn(cve, gesamt + lesen("ENTWICKLER.md"))
        im_git = subprocess.run(["git", "ls-files"], cwd=WURZEL, capture_output=True, text=True, check=True).stdout.splitlines()
        for pfad in im_git:
            n = os.path.basename(pfad)
            self.assertFalse(n.lower().endswith((".dll", ".so", ".a")) and "openssl" in n.lower() or n in ("libcrypto-3.dll", "libssl-3.dll"),
                             f"gebaute Datei im Git: {pfad}")

    def test_drittlizenzen_gleich_in_app_und_stamm(self):
        """DRITTLIZENZEN.md im Stamm und app/web/lizenzen/ nennen OpenSSL gleich (eigener Bau, 3.5.10 plus zwei Korrekturen)."""
        a, b = lesen("DRITTLIZENZEN.md"), lesen("app", "web", "lizenzen", "DRITTLIZENZEN.md")
        zeilen = lambda t: [z for z in t.splitlines() if "OpenSSL" in z]
        self.assertEqual(zeilen(a), zeilen(b))
        self.assertTrue(any("Korrektur" in z or CVES[0] in z for z in zeilen(a)), "DRITTLIZENZEN nennt den eigenen Bau nicht")


if __name__ == "__main__":
    unittest.main()
