# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Pflege 12.12.2026 (N5, N8, Werkzeug-Reste), unabhängig vom Bauteam geschrieben:
N5 keine „Synchronisierung“ mehr in Kommentaren und Docstrings, N8 Zustand der Seite Jahr mit langen Werten und großer Schrift,
release.py findet den Update-Signaturschlüssel auch ohne Umgebung (Standardort außerhalb des Repos) oder sagt klar, wie,
toter ERLAUBT-Eintrag „2026-11- | 18“ weg, Manifest der Desktop-Fassung mit den Kopfzeilen des Fensters ohne 403.
Nie mit dem echten Schlüssel: Der Standardort wird in jedem Test auf einen Wegwerf-Ordner umgebogen."""
import ast
import http.client
import io
import json
import os
import re
import tempfile
import threading
import tokenize
import unittest
from unittest import mock

from daten import signatur, update
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402
try:
    from werkzeuge.bauen import release
    from werkzeuge.pruefen import update_spiegel
except ImportError:                                           # in der Weitergabe nicht dabei (nur am Bau-Rechner)
    release = update_spiegel = None

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ALT = "Synchronisierung"                                   # sichtbar heißt es überall „Synchronisieren“ (N5)
CODE_ORDNER = ("app", "werkzeuge", "anmeldedienst", "mobil", "doku")
NICHT_DURCHSUCHEN = {"build", "node_modules", "__pycache__", ".gradle", "fertige-apps", "design", ".git", "graphify-out"}
PY, JS = (".py",), (".js", ".mjs")
BEZEICHNER = r"[a-z0-9_]Synchronisierung|[Ss]ynchronisierung_|\bsynchronisierung\w*\s*[=(:]"     # syncSynchronisierung, synchronisierung_x, synchronisierung(
JAHR_ZUSTAENDE = os.path.join(WURZEL, "werkzeuge", "pruefen", "zustaende", "jahr.mjs")
QUOTE_ZWEI_STELLEN = r"\b\d{2},\d\d(\s|\\u00a0|&nbsp;)?%"       # Quote unter 100 % mit zwei Nachkommastellen, etwa „51,08 %“
PRUEF_DESIGN = os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_design.mjs")
VERSION = "20261212.2000"
GEHEIM = "cd" * 32
FENSTER_KOPF = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "manifest"}   # so holt WebView2 ein Manifest mit use-credentials


def code_dateien(endungen: tuple):
    """Alle Quelldateien mit diesen Endungen in den Code-Ordnern und im Stammordner (ohne Bau-Reste und Tests)."""
    for name in os.listdir(WURZEL):
        if name.endswith(endungen):
            yield os.path.join(WURZEL, name)
    for ordner in CODE_ORDNER:
        for wurzel, unter, dateien in os.walk(os.path.join(WURZEL, ordner)):
            unter[:] = [u for u in unter if u not in NICHT_DURCHSUCHEN]
            yield from (os.path.join(wurzel, d) for d in dateien if d.endswith(endungen))


def py_kommentare(text: str) -> list:
    """Kommentare (#) und Docstrings einer Python-Datei -> [(Zeile, Text)]."""
    funde = [(t.start[0], t.string) for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type == tokenize.COMMENT]
    for knoten in ast.walk(ast.parse(text)):
        if isinstance(knoten, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(knoten, clean=False):
            funde.append((knoten.body[0].lineno, ast.get_docstring(knoten, clean=False)))
    return funde


def js_kommentare(text: str) -> list:
    """Zeilenkommentare (//, nicht in https://) und Blockkommentare einer JavaScript-Datei -> [(Zeile, Text)]."""
    funde = [(i, m.group(1)) for i, z in enumerate(text.splitlines(), 1) for m in [re.search(r"(?:^|[\s;,)}\]])//(.*)$", z)] if m]
    funde += [(text.count("\n", 0, m.start()) + 1, m.group(0)) for m in re.finditer(r"/\*.*?\*/", text, re.S)]
    return funde


class N5KeineSynchronisierungImCode(unittest.TestCase):
    """N5: Kommentare und interne Namen sagen „Synchronisieren“ wie die Oberfläche. API-Felder, Datenbank und Sync-Formate bleiben
    (sie enthalten das Wort ohnehin nicht); sichtbare Texte der Werkzeuge (Prüf-Etiketten, Lies-mich) prüft dieser Test nicht."""

    def test_app_ohne_das_wort(self):
        """In der App (Rechenkern, Server, Oberfläche) steht das Wort nirgends, auch nicht in Texten: sichtbar heißt es „Synchronisieren“."""
        funde = []
        for pfad in code_dateien(PY + JS + (".html", ".css", ".java", ".kt")):
            if not pfad.startswith(os.path.join(WURZEL, "app") + os.sep):
                continue
            with open(pfad, encoding="utf-8") as f:
                funde += [f"{os.path.relpath(pfad, WURZEL)}:{i}" for i, z in enumerate(f, 1) if ALT in z]
        self.assertEqual(funde, [], "„Synchronisierung“ in der App")

    def test_python_kommentare_und_docstrings(self):
        """Kein Kommentar und kein Docstring in Python (App, Werkzeuge, Anmeldedienst, mobil, Stammordner) sagt „Synchronisierung“."""
        funde = []
        for pfad in code_dateien(PY):
            with open(pfad, encoding="utf-8") as f:
                text = f.read()
            funde += [f"{os.path.relpath(pfad, WURZEL)}:{i}" for i, k in py_kommentare(text) if ALT in k]
        self.assertEqual(funde, [])

    def test_javascript_kommentare(self):
        """Kein Kommentar in JavaScript (Oberfläche, Prüfwerkzeuge, Zustände der Design-Prüfung, doku/*.js) sagt „Synchronisierung“."""
        funde = []
        for pfad in code_dateien(JS):
            with open(pfad, encoding="utf-8") as f:
                text = f.read()
            funde += [f"{os.path.relpath(pfad, WURZEL)}:{i}" for i, k in js_kommentare(text) if ALT in k]
        self.assertEqual(funde, [])

    def test_keine_internen_namen(self):
        """Kein Bezeichner (Variable, Funktion, Klasse) enthält das alte Wort, in keiner Schreibweise."""
        funde = []
        for pfad in code_dateien(PY + JS):
            with open(pfad, encoding="utf-8") as f:
                funde += [f"{os.path.relpath(pfad, WURZEL)}:{i}" for i, z in enumerate(f, 1) if re.search(BEZEICHNER, z)]
        self.assertEqual(funde, [])

    def test_entwickler_doku_ohne_das_wort(self):
        """ENTWICKLER.md geht in die Weitergabe und nennt „Synchronisieren“ als Schreibweise: das alte Wort nur in dieser Regel selbst."""
        with open(os.path.join(WURZEL, "ENTWICKLER.md"), encoding="utf-8") as f:
            funde = [i for i, z in enumerate(f, 1) if ALT in z and f"statt „{ALT}“" not in z]
        self.assertEqual(funde, [], "„Synchronisierung“ in ENTWICKLER.md")

    def test_entwickler_regel_nennt_den_geltungsbereich(self):
        """Die Regel gilt nur, wo die Wächter suchen (App und Werkzeuge), und nennt Tests als Ausnahme, sonst verspricht sie zu viel."""
        with open(os.path.join(WURZEL, "ENTWICKLER.md"), encoding="utf-8") as f:
            regel = next(z for z in f if f"statt „{ALT}“" in z)
        self.assertIn("Im Code von App und Werkzeugen", regel)
        self.assertIn("Tests und API-Felder", regel)

    def test_entwickler_signatur_ohne_doppelte_klammer(self):
        """Release-Schritt zum Signieren: keine zwei Klammern direkt hintereinander."""
        with open(os.path.join(WURZEL, "ENTWICKLER.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("außerhalb des Repos) (`werkzeuge/bauen/signieren.py`", text)

    def test_kommentar_finder_trifft(self):
        """Gegenprobe der Suche: Sie findet das Wort in Kommentar und Docstring, nicht in einem Text und nicht in einer Adresse."""
        py = '"""Synchronisierung."""\nx = "Synchronisierung"  # Synchronisierung\n'
        self.assertEqual([i for i, k in py_kommentare(py) if ALT in k], [2, 1])
        js = 'const a = "Synchronisierung"; // Synchronisierung\nconst u = "https://x";\n/* Synchronisierung */'
        self.assertEqual([i for i, k in js_kommentare(js) if ALT in k], [1, 3])


def jahr_zustaende() -> dict:
    """Zustände aus werkzeuge/pruefen/zustaende/jahr.mjs: Name -> Klick-Skript (Text bis zum nächsten Zustand)."""
    with open(JAHR_ZUSTAENDE, encoding="utf-8") as f:
        text = f.read()
    teile = re.split(r'\n\s*\["(jahr/[^"]+)", "jahr",', text)
    return dict(zip(teile[1::2], teile[2::2]))


class N8JahrLangeWerteGrosseSchrift(unittest.TestCase):
    """N8: „Summe“ lag über „51,08 %“. jahr/lange-werte deckt nur 100,00 % bei normaler Schrift ab; der neue Zustand erzwingt eine Quote mit
    zwei Nachkommastellen unter 100 % und große Schrift und misst die Überlappung in der Tabelle der Monate samt Zeile Summe."""

    def kandidaten(self) -> dict:
        """Zustände der Seite Jahr außer dem alten jahr/lange-werte, die lange Werte und große Schrift verbinden."""
        return {n: s for n, s in jahr_zustaende().items() if n != "jahr/lange-werte" and re.search(r"fontSize|__schrift|schrift", s, re.I)
                and re.search(QUOTE_ZWEI_STELLEN, s) and "jahr-tab" in s}

    def test_zustand_mit_quote_und_grosser_schrift(self):
        self.assertTrue(self.kandidaten(), "kein Zustand der Seite Jahr mit Quote wie „51,08 %“ und großer Schrift")

    def test_zustand_misst_ueberlappung_der_zellen(self):
        """Der Zustand wirft bei Überlappung (wie jahr/lange-werte: Textbreite statt Zellbreite) und schließt die Zeile Summe ein."""
        for name, skript in self.kandidaten().items():
            with self.subTest(name=name):
                self.assertIn("throw new Error", skript)
                self.assertRegex(skript, r"createRange|getClientRects|scrollWidth")
                self.assertRegex(skript, r"tr\b|tfoot|Summe")

    def test_zustand_steht_in_der_phase_demo(self):
        """Nur Zustände in DEMO (oder einer anderen Liste) laufen; der neue Zustand steht vor „export const SONDER“."""
        with open(JAHR_ZUSTAENDE, encoding="utf-8") as f:
            demo = f.read().split("export const SONDER")[0]
        for name in self.kandidaten():
            self.assertIn(f'["{name}", "jahr",', demo)


class ErlaubtOhneToteEintraege(unittest.TestCase):
    """Die Ausnahme für den Dateinamen „2026-11- | 18“ im Papierkorb greift nicht mehr: Titel tragen kein Datum, die Rückfrage schützt die
    Bindestriche (dateiNameAmStueck). Ein toter Eintrag verdeckte einen neuen echten Umbruch an derselben Stelle."""

    def test_eintrag_entfernt(self):
        with open(PRUEF_DESIGN, encoding="utf-8") as f:
            text = f.read()
        for rest in (r"„\d{4}-\d\d- \| \d\d", "Name einer Sicherung im Papierkorb ist ein Dateiname"):
            self.assertFalse(rest in text, f"toter ERLAUBT-Eintrag noch da: {rest}")      # assertNotIn druckte die ganze Datei


def standard_namen() -> list:
    """Name der Konstante mit dem Standardort des Update-Signaturschlüssels in release.py (Bauteam wählt den Namen): Text, absoluter Pfad,
    Name beginnt mit SIGNATUR. Leer, wenn es keinen Standardort gibt oder release.py fehlt."""
    if release is None:
        return []
    return [n for n, w in vars(release).items() if n.startswith("SIGNATUR") and isinstance(w, str) and os.path.isabs(w) and " " not in w and "\n" not in w]


STANDARD_WERTE = [vars(release)[n] for n in standard_namen()]      # echte Pfade beim Import, vor jedem Patch (nur der Text, nie die Datei)


def pruef_schluessel(pfad: str) -> str:
    """Prüfschlüssel (RFC 8032 Testfall 1, nie der echte) als Datei."""
    with open(pfad, "w", encoding="ascii") as f:
        f.write(update_spiegel.PRUEF_PRIVAT.hex())
    return pfad


@unittest.skipIf(release is None, "release.py nur am Bau-Rechner, nicht in der Weitergabe")
class SignaturSchluesselOhneUmgebung(unittest.TestCase):
    """release.py nach PC-Neustart: ZEITERFASSUNG_SIGNATUR war weg, das Release brach ab. Lösung des Bauteams: ein Standardort außerhalb des
    Repos (wie SCHLUESSEL für keystore.properties) oder eine Meldung, die sagt, wie man die Umgebung dauerhaft setzt."""

    def setUp(self):
        """Wegwerf-Ordner; jede Konstante mit Standardort zeigt auf eine Datei darin, die (noch) fehlt. So liest kein Test den echten Schlüssel."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ordner, self.standard = t.name, os.path.join(t.name, "standard.txt")
        self.namen = standard_namen()
        for n in self.namen:
            p = mock.patch.object(release, n, self.standard)
            p.start()
            self.addCleanup(p.stop)
        self.datei = os.path.join(t.name, "Zeiterfassung-Windows.zip")
        with open(self.datei, "wb") as f:
            f.write(b"zip")

    def ohne_umgebung(self):
        """Umgebung ohne ZEITERFASSUNG_SIGNATUR (wie nach dem Neustart), öffentlicher Prüfschlüssel in der App."""
        umgebung = {k: v for k, v in os.environ.items() if k != release.SIGNATUR_UMGEBUNG}
        return mock.patch.dict(os.environ, umgebung, clear=True), mock.patch.object(update, "OEFFENTLICH", update.PRUEF_OEFFENTLICH)

    def test_standardort_oder_anleitung(self):
        """Eine der beiden Lösungen ist da: Standardort oder eine Meldung, die das dauerhafte Setzen nennt (setx bzw. „dauerhaft“)."""
        self.assertTrue(self.namen or re.search(r"setx|dauerhaft", release.SIGNATUR_FEHLT, re.I),
                        "weder Standardort noch Anleitung zum dauerhaften Setzen in SIGNATUR_FEHLT")

    def test_standardort_ausserhalb_des_repos(self):
        """Der Standardort liegt nie im Repo (sonst landete der private Schlüssel im Git oder in einer Weitergabe)."""
        if not self.namen:
            self.skipTest("kein Standardort (Lösung über die Meldung)")
        for wert in STANDARD_WERTE:
            pfad = os.path.normcase(os.path.abspath(wert))
            self.assertFalse(pfad.startswith(os.path.normcase(release.QUELLE) + os.sep), wert)
            self.assertNotIn(os.sep + "app" + os.sep, pfad)

    def test_ohne_umgebung_gilt_der_standardort(self):
        """Ohne Umgebung, Schlüssel am Standardort: Vorbedingung grün, .sig entsteht und ist gültig."""
        if not self.namen:
            self.skipTest("kein Standardort (Lösung über die Meldung)")
        pruef_schluessel(self.standard)
        umgebung, oeffentlich = self.ohne_umgebung()
        with umgebung, oeffentlich:
            release.signatur_schluessel_pruefen()
            release.signaturen_schreiben(VERSION, [self.datei])
        with open(self.datei + ".sig", "rb") as f:
            sig, _ = update._sig_lesen(f.read())
        self.assertTrue(signatur.pruefen(update.PRUEF_OEFFENTLICH, sig, update.nachricht(VERSION, os.path.basename(self.datei), update._sha256(self.datei))))

    def test_umgebung_geht_vor(self):
        """Ist die Umgebung gesetzt, gilt sie (zur Laufzeit gelesen, nicht beim Import); der Standardort ist dann egal, auch wenn er unbrauchbar ist."""
        with open(self.standard, "w", encoding="ascii") as f:
            f.write("zz")
        eigen = pruef_schluessel(os.path.join(self.ordner, "eigen.txt"))
        with mock.patch.dict(os.environ, {release.SIGNATUR_UMGEBUNG: eigen}), mock.patch.object(update, "OEFFENTLICH", update.PRUEF_OEFFENTLICH):
            release.signatur_schluessel_pruefen()
            release.signaturen_schreiben(VERSION, [self.datei])
        self.assertTrue(os.path.isfile(self.datei + ".sig"))

    def test_fehlt_ueberall_klare_meldung(self):
        """Weder Umgebung noch Standardort: Abbruch vor dem Bau, die Meldung nennt die Umgebung, den Standardort (falls es ihn gibt) und wie man
        den Schlüssel anlegt; nie einen Schlüsselinhalt."""
        umgebung, oeffentlich = self.ohne_umgebung()
        with umgebung, oeffentlich, self.assertRaises(release.Abbruch) as f:
            release.signatur_schluessel_pruefen()
        text = str(f.exception)
        self.assertIn("ZEITERFASSUNG_SIGNATUR", text)
        self.assertIn("signieren.py anlegen", text)
        if self.namen:
            self.assertIn(self.standard.replace("\\", "/"), text.replace("\\", "/"))
        self.assertNotIn(update_spiegel.PRUEF_PRIVAT.hex(), text)

    def test_fehlt_kein_bau(self):
        """Wie bisher: Schritt 1 der Vorbedingungen bricht ab, ohne Umgebung und ohne Datei am Standardort."""
        umgebung, oeffentlich = self.ohne_umgebung()
        with umgebung, oeffentlich:
            _, schritt = release.vorbedingungen(pruef_schluessel(os.path.join(self.ordner, "keystore.properties")), {}, [])[0]
            with self.assertRaises(release.Abbruch):
                schritt()

    def test_fremder_schluessel_am_standardort_bricht_ab(self):
        """Am Standardort liegt ein Schlüssel, der nicht zu update.OEFFENTLICH passt: Abbruch, keine .sig, kein Inhalt in der Meldung."""
        if not self.namen:
            self.skipTest("kein Standardort (Lösung über die Meldung)")
        pruef_schluessel(self.standard)
        umgebung, _ = self.ohne_umgebung()
        with umgebung, mock.patch.object(update, "OEFFENTLICH", bytes(32)), self.assertRaises(release.Abbruch) as f:
            release.signaturen_schreiben(VERSION, [self.datei])
        self.assertFalse(os.path.exists(self.datei + ".sig"))
        self.assertNotIn(update_spiegel.PRUEF_PRIVAT.hex(), str(f.exception))

    def test_alte_tests_biegen_den_standardort_um(self):
        """Tests, die „Schlüssel fehlt“ mit leerer Umgebung prüfen, müssen den Standardort umbiegen: sonst läsen sie auf dem Bau-Rechner den
        echten Schlüssel (und würden grün statt rot)."""
        if not self.namen:
            self.skipTest("kein Standardort (Lösung über die Meldung)")
        for datei in ("test_release.py", "test_update_release.py", "test_gegen_ze_update_windows_0812.py"):
            with open(os.path.join(WURZEL, "tests", datei), encoding="utf-8") as f:
                text = f.read()
            with self.subTest(datei=datei):
                self.assertTrue(any(n in text for n in self.namen), f"{datei} biegt den Standardort nicht um")


class ManifestImFenster(unittest.TestCase):
    """N8 Manifest: Die Windows-Fassung holt manifest.webmanifest mit crossorigin=use-credentials (Kopfzeilen wie WebView2). Mit dem Cookie des
    Fensters 200 und gültiges JSON samt Bildern; ohne Cookie 403 ohne interne Details."""

    @classmethod
    def setUpClass(cls):
        """Dienst der lokalen Fassung (mit Zugangsgeheimnis) mit leerem Datenordner."""
        import server
        cls.tmp = tempfile.TemporaryDirectory()
        cls.httpd, _ = server.erstellen(cls.tmp.name, 0, "127.0.0.1", "", GEHEIM)
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.port = cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        """Dienst anhalten, Ordner löschen."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def holen(self, pfad: str, cookie: bool = True):
        """GET mit den Kopfzeilen des Fensters -> (Status, Kopfzeilen, Inhalt)."""
        kopf = {**FENSTER_KOPF, "Origin": f"http://127.0.0.1:{self.port}", **({"Cookie": "ho_zugang=" + GEHEIM} if cookie else {})}
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", pfad, headers=kopf)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def test_manifest_mit_cookie(self):
        s, h, b = self.holen("/manifest.webmanifest")
        self.assertEqual(s, 200)
        self.assertTrue(h["Content-Type"].startswith("application/manifest+json"))
        self.assertEqual(json.loads(b)["start_url"], "./")

    def test_bilder_des_manifests_mit_cookie(self):
        """Jedes Bild aus dem Manifest lädt (sonst meldet die Konsole des Fensters den Fehler beim Bild)."""
        bilder = [i["src"] for i in json.loads(self.holen("/manifest.webmanifest")[2])["icons"]]
        self.assertTrue(bilder)
        for src in bilder:
            with self.subTest(src=src):
                self.assertEqual(self.holen("/" + src)[0], 200)

    def test_ausgelieferte_seite_holt_manifest_mit_cookie(self):
        """Die ausgelieferte Startseite (nach Bündel und Kennung, nicht nur die Quelle) trägt crossorigin=use-credentials am Manifest."""
        s, _, b = self.holen("/")
        self.assertEqual(s, 200)
        link = re.search(r'<link rel="manifest"[^>]*>', b.decode("utf-8"))
        self.assertIsNotNone(link)
        self.assertIn('crossorigin="use-credentials"', link.group(0))

    def test_ohne_cookie_403_ohne_details(self):
        s, _, b = self.holen("/manifest.webmanifest", cookie=False)
        self.assertEqual(s, 403)
        self.assertNotRegex(b.decode("utf-8", "replace"), r"Traceback|\.py|SQLite|ho_zugang|" + GEHEIM)


if __name__ == "__main__":
    unittest.main()
