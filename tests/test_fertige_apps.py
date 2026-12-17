# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Anleitungen der fertigen Apps stehen im Wiki des App-Repos (Entscheidung 18.11.2026).
Geprüft wird: Jede README in fertige-apps/ verweist mit voller Adresse auf eine Wiki-Seite, die es im lokalen Wiki gibt."""
import ast
import os
import re
import unittest

try:
    from werkzeuge.bauen import fertige_apps                                            # fehlt in der Weitergabe-Kopie selbst
except ImportError:
    fertige_apps = None

# Wiki neben dem Repo; ZEITERFASSUNG_WIKI zeigt aus einer Arbeitskopie (dort fehlt es daneben) auf das lokale Wiki
WIKI_ORDNER = os.environ.get("ZEITERFASSUNG_WIKI") or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "zeiterfassung-app.wiki")
PAKETE = ("windows", "android", "iphone", "nas")


def _anker(ueberschrift: str) -> str:
    """Anker, den GitHub aus einer Überschrift macht: klein, Leerzeichen zu Bindestrich, Satzzeichen weg."""
    return re.sub(r"[^\w\- ]", "", ueberschrift.strip().lower()).replace(" ", "-")


@unittest.skipIf(fertige_apps is None, "nur im Quellprojekt")
class ReadmeVerweistAufsWiki(unittest.TestCase):
    """README je Paket: Titel, Version, Verweise ins Wiki."""

    def test_genau_diese_pakete(self):
        """Seit 19.11.2026 nur noch Windows, Android, iPhone und NAS: Nur diese Ordner bekommen eine README und eine Zeile in LIESMICH.md."""
        self.assertEqual(set(fertige_apps.ANLEITUNG), set(PAKETE))

    def test_jedes_paket_mit_wiki_adresse(self):
        for paket in PAKETE:
            text = fertige_apps.readme(paket, "1")
            self.assertTrue(text.startswith("# "), paket)
            self.assertIn("Version 1", text)
            self.assertIn(fertige_apps.WIKI + fertige_apps.ANLEITUNG[paket][1], text)

    def test_windows_nennt_notweg_fuer_zip_aus_dem_internet(self):
        """Lädt .NET die markierten Dateien nicht, kommt kein App-Fenster: Der Notweg steht in der README der Windows-App."""
        self.assertIn("Eigenschaften > Zulassen", fertige_apps.readme("windows", "1"))
        self.assertNotIn("Zulassen", fertige_apps.readme("android", "1"))

    def test_liesmich_zeile_mit_wiki(self):
        zeile = fertige_apps.nas_zeile(__file__)
        self.assertIn(fertige_apps.WIKI, zeile)

    def test_liesmich_nennt_update_ehrlich(self):
        """Datenschutz-Satz der LIESMICH nennt Takt (30 Tage, täglich), Laden von github.com und Signatur (update.py)."""
        quelle = open(fertige_apps.__file__, encoding="utf-8").read()
        for teil in ("alle 30 Tage", "täglich", "lädt die App ihre Datei von github.com", "prüft die Signatur"):
            self.assertIn(teil, quelle)


@unittest.skipIf(fertige_apps is None or not os.path.isdir(WIKI_ORDNER), "nur mit lokalem Wiki")
class WikiSeitenGibtEs(unittest.TestCase):
    """Jede verlinkte Seite liegt als Datei im lokalen Wiki, jeder Anker als Überschrift darin."""

    def pruefe_verweise(self, quelle: str, text: str) -> None:
        """Jede volle Wiki-Adresse in text: Seite als Datei im lokalen Wiki, Anker als Überschrift darin."""
        for adresse in re.findall(re.escape(fertige_apps.WIKI) + r"([\w\-#]+)", text):
            seite, _, anker = adresse.partition("#")
            pfad = os.path.join(WIKI_ORDNER, seite + ".md")
            self.assertTrue(os.path.isfile(pfad), f"{quelle}: Wiki-Seite {seite} fehlt")
            if anker:
                with open(pfad, encoding="utf-8") as f:
                    anker_da = {_anker(z.lstrip("#")) for z in f if z.startswith("#")}
                self.assertIn(anker, anker_da, f"{quelle}: Abschnitt #{anker} fehlt in {seite}")

    def test_seiten_und_anker(self):
        for paket in PAKETE:
            self.pruefe_verweise(paket, fertige_apps.readme(paket, "1"))

    def test_readme_des_app_repos_und_compose(self):
        """Seit 22.11.2026 stehen alle Anleitungen nur im Wiki: Auch die README des App-Repos und der Kopf von compose.yaml zeigen auf vorhandene Seiten."""
        from werkzeuge.bauen import weitergabe_bauen
        with open(os.path.join(fertige_apps.QUELLE, "mobil", "web", "APP-REPO.md"), encoding="utf-8") as f:
            self.pruefe_verweise("APP-REPO.md", f.read())
        self.pruefe_verweise("compose.yaml", weitergabe_bauen.NAS_KOPF)

    def test_tiefenlinks_der_hilfe(self):
        """Seit 22.11.2026: Abschnitte der Hilfe verlinken ihre Wiki-Seite (HILFE_WIKI in hilfe.js); jede Seite und jeder Abschnitt muss es geben."""
        with open(os.path.join(fertige_apps.QUELLE, "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            ziele = re.findall(r'^  \w+: "([\w\-#]+)"', re.search(r"const HILFE_WIKI = \{(.*?)\};", f.read(), re.S)[1], re.M)
        self.assertGreaterEqual(len(ziele), 5)
        self.pruefe_verweise("hilfe.js", " ".join(fertige_apps.WIKI + z for z in ziele))


@unittest.skipIf(fertige_apps is None, "nur im Quellprojekt")
class ZipEinmal(unittest.TestCase):
    """Werkzeug-Fund 10 (08.12.2026): Ein Zip im Speicher liest nur fertige_apps.zip_lesen; die Windows-Prüfung hat keine eigene Kopie."""

    def test_windows_pruefung_nutzt_zip_lesen(self):
        """pruef_windows_app.py definiert kein zip_inhalt und ruft fertige_apps.zip_lesen."""
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge", "pruefen", "pruef_windows_app.py")
        with open(pfad, encoding="utf-8") as f:
            quelltext = f.read()
        namen = {k.name for k in ast.walk(ast.parse(quelltext)) if isinstance(k, ast.FunctionDef)}
        self.assertNotIn("zip_inhalt", namen)
        self.assertIn("fertige_apps.zip_lesen(", quelltext)


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(fertige_apps is None, "nur im Quellprojekt")
class VersionLesen(unittest.TestCase):
    """fertige_apps.version() liest nur die Zeile VERSION (nicht PRUEFVERSION davor); die Paket-Prüfung der Windows-App nutzt dieselbe Funktion."""

    def test_echte_urheber_datei(self):
        """Arbeitsbaum: die Zeile VERSION aus app/urheber.py, so wie urheber.VERSION."""
        import urheber
        self.assertEqual(urheber.VERSION, fertige_apps.version())

    def test_gestempelte_kopie(self):
        """Gestempelte Kopie mit PRUEFVERSION davor: die gestempelte Nummer."""
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as quelle:
            os.makedirs(os.path.join(quelle, "app"))
            with open(os.path.join(quelle, "app", "urheber.py"), "w", encoding="utf-8") as f:
                f.write('PRUEFVERSION = "pruefversion"\nVERSION = "20261201.1742"               # Stempel\n')
            with mock.patch.object(fertige_apps, "QUELLE", quelle):
                self.assertEqual("20261201.1742", fertige_apps.version())

    def test_schliesst_die_datei(self):
        """Verschlanken V8 (08.12.2026): kein offenes open(...).read() mehr."""
        import gc
        import warnings
        with warnings.catch_warnings(record=True) as warnungen:
            warnings.simplefilter("always", ResourceWarning)
            fertige_apps.version()
            gc.collect()
        self.assertEqual([], [w for w in warnungen if issubclass(w.category, ResourceWarning)])

    def test_eine_lesefunktion_fuer_bauwerkzeuge(self):
        """Verschlanken V2 (08.12.2026): release und fertige_apps lesen die Version über version_setzen.version_lesen, nicht je mit eigenem Muster."""
        from unittest import mock
        import version_setzen
        from werkzeuge.bauen import release
        with mock.patch.object(version_setzen, "version_lesen", return_value="20991231.2359") as lesen:
            self.assertEqual(("20991231.2359", "20991231.2359"), (fertige_apps.version(), release.version_lesen()))
        self.assertEqual([mock.call(fertige_apps.QUELLE), mock.call(release.QUELLE)], lesen.call_args_list)

    def test_eine_summenfunktion_fuer_bauwerkzeuge(self):
        """Verschlanken V6 (08.12.2026): SHA-256 einer Datei steht einmal, neben web_bauen.lesen; release und fertige_apps nutzen sie."""
        import hashlib
        import tempfile
        from unittest import mock
        from werkzeuge.bauen import release, web_bauen
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "a.zip")
            with open(pfad, "wb") as f:
                f.write(b"inhalt")
            self.assertEqual(hashlib.sha256(b"inhalt").hexdigest(), web_bauen.summe(pfad))
            self.assertIs(web_bauen.summe, fertige_apps.summe)
            with mock.patch.object(web_bauen, "summe", return_value="ab12"):
                self.assertEqual("ab12  a.zip\n", release.summen_zeile(pfad))

    def test_windows_pruefung_nutzt_dieselbe_funktion(self):
        """pruef_windows_app.py schneidet die Version nicht selbst aus (traf sonst PRUEFVERSION), sondern fragt fertige_apps.version()."""
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge", "pruefen", "pruef_windows_app.py")
        with open(pfad, encoding="utf-8") as f:
            text = f.read()
        self.assertFalse("split('VERSION = \"')" in text, "eigener Ausschnitt der Version")
        self.assertTrue("fertige_apps.version()" in text, "fertige_apps.version() fehlt")


@unittest.skipIf(fertige_apps is None, "nur im Quellprojekt")
class DateinamenWieJetztAktualisieren(unittest.TestCase):
    """„Jetzt aktualisieren“ (Entscheidung des Entwicklers 06.12.2026) verlinkt …/releases/latest/download/<Datei>: Die Namen der Release-Anhänge
    stehen nur in update.DATEIEN, fertige_apps übernimmt sie; die Hilfe nennt den Knopf in der Datenschutz-Aussage."""

    def test_namen_aus_update(self):
        from daten import update
        self.assertEqual((fertige_apps.WINDOWS_ZIP, fertige_apps.ANDROID_APK, fertige_apps.NAS_ZIP), (update.DATEIEN["desktop"], update.DATEIEN["android"], update.DATEIEN["server"]))
        from werkzeuge.bauen import weitergabe_bauen
        self.assertEqual(weitergabe_bauen.FERTIGE_APPS, tuple(f"fertige-apps/{o}/{update.DATEIEN[p]}" for o, p in (("windows", "desktop"), ("android", "android"), ("nas", "server"))))

    def test_hilfe_nennt_den_knopf(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            hilfe = f.read()
        self.assertIn("<b>Jetzt aktualisieren</b> öffnet die Datei der neuesten Version im Browser", hilfe)
