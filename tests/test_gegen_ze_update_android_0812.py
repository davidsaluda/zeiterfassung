# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (unabhängig vom Bauteam) zu Auftrag 08.12.2026, Plan A6: Selbst-Update der Android-Hülle (Schnittstelle U in tasks/schnittstelle-update.md)
und Android-Funde Nr. 1, 3, 6, 7, 8, 9, 10, 11, 13 aus der Fundliste Hüllen.

Ankern nur an Namen aus der Schnittstelle und an Android-Bezeichnern; wo der Auftrag zwei Lösungen erlaubt (Fund 1: Alias oder Geheimnis,
Ergebnis-Empfänger: Manifest oder RECEIVER_NOT_EXPORTED), gelten beide. Erwartete Fehlertexte stehen hier als Konstanten aus der Schnittstelle,
damit ein Rot nur an der Android-Hülle hängt. Die Routen-Klasse braucht zusätzlich app/daten/update.py von A5."""
import http.client
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare  # noqa: E402

from daten import update as _update  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402

# Diese Fälle brauchen update.FEHLER und die Routen von A5; bis zum Merge mit ze-update-windows-0812 übersprungen statt rot
BRAUCHT_A5 = unittest.skipUnless(hasattr(_update, "FEHLER"), "braucht A5 (daten.update.FEHLER, Routen)")

PAKET = "de.zeiterfassung.app"
JAVA = os.path.join(HAUPT, "java", "de", "zeiterfassung", "app")
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
RECHTE_UPDATE = ("android.permission.REQUEST_INSTALL_PACKAGES", "android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION")
CONFIG_PFLICHT = {"orientation", "screenSize", "keyboardHidden", "uiMode", "screenLayout", "smallestScreenSize", "density", "keyboard",
                  "navigation", "fontScale"}
# Feste Texte aus Schnittstelle U (update.FEHLER); hier abgeschrieben, damit ein falscher Text in A5 auffällt (die Fälle laufen erst mit A5, BRAUCHT_A5)
FEHLER_ABGEBROCHEN = "Installation abgebrochen."
FEHLER_ANDROID = "Android hat die Installation abgelehnt."
APK = "Zeiterfassung-Android.apk"
STATUS_SUCCESS, STATUS_FAILURE, STATUS_ABORTED = 0, 1, 3          # PackageInstaller.STATUS_*
ANDROID_EMPFAENGER_MS = 10_000                                     # so lange lässt Android einem Empfänger nach goAsync
STILL_AB_API = 31
SCHLUESSELWOERTER = {"if", "for", "while", "switch", "catch", "synchronized", "return", "new"}


def _java(name: str) -> str:
    """Eine Java-Datei der Hülle ohne Kommentare."""
    return _ohne_kommentare(_lesen(JAVA, name))


def _alle_java() -> str:
    """Alle Java-Dateien der Hülle ohne Kommentare, hintereinander."""
    return "\n".join(_java(n) for n in sorted(os.listdir(JAVA)) if n.endswith(".java"))


def _klammer_ende(text: str, auf: int) -> int:
    """Index hinter der zu text[auf] ('{') passenden schließenden Klammer (Zeichenketten in Java werden übersprungen)."""
    tiefe, i, in_text = 0, auf, False
    while i < len(text):
        z = text[i]
        if in_text:
            if z == "\\":
                i += 1
            elif z == '"':
                in_text = False
        elif z == '"':
            in_text = True
        elif z == "{":
            tiefe += 1
        elif z == "}":
            tiefe -= 1
            if tiefe == 0:
                return i + 1
        i += 1
    return len(text)


def _methode(java: str, name: str, parameter: str = None) -> str:
    """Rumpf der ersten deklarierten Methode name (mit Rückgabetyp davor); "" wenn es sie nicht gibt (dann sagt der Test, was fehlt, statt IndexError).
    parameter: Regex für die Parameterliste, None = beliebig."""
    muster = r"[\w<>\[\].]+\s+" + re.escape(name) + r"\s*\(" + (parameter if parameter is not None else r"[^)]*") + r"\)\s*(?:throws[^{;]*)?\{"
    m = re.search(muster, java)
    return java[m.end() - 1:_klammer_ende(java, m.end() - 1)] if m else ""


def _deklarationen(java: str, name: str) -> list:
    """Rümpfe aller deklarierten Methoden name (Brücke und Activity dürfen gleich heißen)."""
    muster = r"[\w<>\[\].]+\s+" + re.escape(name) + r"\s*\([^)]*\)\s*(?:throws[^{;]*)?\{"
    return [java[m.end() - 1:_klammer_ende(java, m.end() - 1)] for m in re.finditer(muster, java)]


def _mit_aufrufen(java: str, name: str) -> str:
    """Rümpfe aller Deklarationen von name plus die Rümpfe der darin aufgerufenen eigenen Methoden (ein Sprung):
    Kleine Hilfsmethoden sind Projektregel, die Prüfung soll nicht an einer bestimmten Aufteilung hängen."""
    eigene = set(re.findall(r"[\w<>\[\].]+\s+(\w+)\s*\([^)]*\)\s*(?:throws[^{;]*)?\{", java)) - SCHLUESSELWOERTER
    rumpfe = _deklarationen(java, name)
    aufgerufen = {n for r in rumpfe for n in re.findall(r"\b(\w+)\s*\(", r)} & eigene - {name}
    return "\n".join(rumpfe + [r for n in sorted(aufgerufen) for r in _deklarationen(java, n)])


def _argumente(aufruf: str) -> int:
    """Zahl der Argumente oberster Ebene in einem Argumenttext (innere Klammern und Zeichenketten zählen nicht mit)."""
    ohne = re.sub(r'"(?:\\.|[^"\\])*"', '""', aufruf)
    while True:
        kuerzer = re.sub(r"\([^()]*\)", "", ohne)
        if kuerzer == ohne:
            return ohne.count(",") + 1
        ohne = kuerzer


def _manifest():
    """Wurzel von AndroidManifest.xml."""
    return ET.parse(os.path.join(HAUPT, "AndroidManifest.xml")).getroot()


def _voll(name: str) -> str:
    """Klassenname aus dem Manifest („.X“) als vollen Namen."""
    return PAKET + name if name.startswith(".") else name


def _komponenten():
    """{voller Name: Element} aller activity, activity-alias und receiver im Manifest."""
    app = _manifest().find("application")
    return {_voll(e.get(ANDROID_NS + "name")): e for e in app if e.tag in ("activity", "activity-alias", "receiver")}


def _handy_start():
    """Lädt handy_start.py der Android-Hülle als eigenes Modul (ohne Chaquopy)."""
    spec = importlib.util.spec_from_file_location("handy_start_gegen_0812", os.path.join(HAUPT, "python", "handy_start.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class KurzeMeldung(unittest.TestCase):
    """Wie TestCase, aber In- und Regex-Prüfungen nennen den durchsuchten Text gekürzt (sonst stünden ganze Java-Dateien in der Ausgabe)."""
    KUERZE = 160

    def _kurz(self, text) -> str:
        """Gekürzte Darstellung eines großen Textes für die Fehlermeldung."""
        t = repr(text)
        return t if len(t) <= self.KUERZE else t[:self.KUERZE] + f"… ({len(t)} Zeichen)"

    def assertIn(self, teil, text, msg=None):
        """teil muss in text stehen."""
        self.assertTrue(teil in text, msg or f"{teil!r} fehlt in {self._kurz(text)}")

    def assertNotIn(self, teil, text, msg=None):
        """teil darf nicht in text stehen."""
        self.assertFalse(teil in text, msg or f"{teil!r} steht in {self._kurz(text)}")

    def assertRegex(self, text, muster, msg=None):
        """muster muss in text passen."""
        self.assertTrue(re.search(muster, text), msg or f"/{muster}/ passt nicht in {self._kurz(text)}")

    def assertNotRegex(self, text, muster, msg=None):
        """muster darf in text nicht passen."""
        self.assertFalse(re.search(muster, text), msg or f"/{muster}/ passt in {self._kurz(text)}")


class ManifestUpdate(KurzeMeldung):
    """Rechte für das Selbst-Update laut Beleg: ohne UPDATE_PACKAGES_WITHOUT_USER_ACTION zeigt auch API 37 den Dialog."""

    def test_beide_rechte_fuer_stilles_update(self):
        """REQUEST_INSTALL_PACKAGES und UPDATE_PACKAGES_WITHOUT_USER_ACTION stehen als uses-permission im Manifest."""
        rechte = {e.get(ANDROID_NS + "name") for e in _manifest().findall("uses-permission")}
        for recht in RECHTE_UPDATE:
            self.assertIn(recht, rechte, f"{recht} fehlt im Manifest")

    def test_nur_launcher_activity_exportiert(self):
        """Bestandsschutz plus Fund 1: exportiert ist höchstens die Launcher-Activity; jeder Empfänger und jeder Alias bleibt nicht exportiert
        (auch der neue Empfänger für das Ergebnis der Installation)."""
        for name, e in _komponenten().items():
            if name == PAKET + ".MainActivity":
                continue
            self.assertEqual(e.get(ANDROID_NS + "exported"), "false", f"{name} ist nicht ausdrücklich exported=false")

    def test_config_changes_vollstaendig(self):
        """Fund 6: Geteilter Bildschirm, Faltgerät, Tastatur, Schriftgröße und Sprache bauen die Activity nicht neu auf (Eingaben blieben sonst nicht)."""
        haupt = _komponenten()[PAKET + ".MainActivity"]
        werte = set((haupt.get(ANDROID_NS + "configChanges") or "").split("|"))
        self.assertEqual(CONFIG_PFLICHT - werte, set(), "configChanges unvollständig")


class InstallerSitzung(KurzeMeldung):
    """PackageInstaller-Session in der Hülle (Schnittstelle U, „Android-Brücke“)."""

    def setUp(self):
        """Liest alle Java-Dateien und MainActivity ohne Kommentare."""
        self.alle = _alle_java()
        self.haupt = _java("MainActivity.java")

    def test_bruecke_installieren_ohne_argument(self):
        """Die Seite reicht keinen Pfad herein: updateInstallieren() ist eine JS-Brücke ohne Parameter, der Pfad kommt aus handy_start.update_pfad."""
        self.assertRegex(self.haupt, r"@(?:android\.webkit\.)?JavascriptInterface\s+public\s+void\s+updateInstallieren\s*\(\s*\)",
                         "JS-Brücke updateInstallieren() ohne Argument fehlt")
        self.assertIn('callAttr("update_pfad"', self.alle, "Pfad nicht aus handy_start.update_pfad geholt")

    def test_bruecke_erlaubnis_mit_weg_zur_einstellung(self):
        """updateErlaubt() -> boolean über canRequestPackageInstalls; updateErlaubnisOeffnen() öffnet ACTION_MANAGE_UNKNOWN_APP_SOURCES nur für das eigene Paket.
        Die Brücke steht in MainActivity, die Ausführung darf in einer Hilfsklasse liegen (Update.java)."""
        self.assertRegex(self.haupt, r"JavascriptInterface\s+public\s+boolean\s+updateErlaubt\s*\(\s*\)", "updateErlaubt() fehlt")
        self.assertRegex(self.haupt, r"JavascriptInterface\s+public\s+void\s+updateErlaubnisOeffnen\s*\(\s*\)", "updateErlaubnisOeffnen() fehlt")
        self.assertIn("canRequestPackageInstalls()", self.alle)
        m = re.search(r"ACTION_MANAGE_UNKNOWN_APP_SOURCES[^;]{0,200};", self.alle)
        self.assertIsNotNone(m, "ACTION_MANAGE_UNKNOWN_APP_SOURCES fehlt")
        self.assertRegex(m.group(0), r'"package:?"', "Einstellung nicht auf das eigene Paket begrenzt")
        self.assertIn("getPackageName()", m.group(0))

    def test_bruecke_nur_fuer_eigene_seite(self):
        """Installieren und Einstellung öffnen nur, wenn die eigene Seite geladen ist (vorher ist eigeneAdresse leer)."""
        for name in ("updateInstallieren", "updateErlaubnisOeffnen"):
            rumpf = _mit_aufrufen(self.haupt, name)
            self.assertTrue(rumpf, f"{name} fehlt")
            self.assertRegex(rumpf, r"eigeneAdresse|eigeneSeite|seiteGeladen", f"{name} prüft nicht, dass die eigene Seite ruft")

    def test_session_still_ab_api_31(self):
        """MODE_FULL_INSTALL, setAppPackageName, ab API 31 setRequireUserAction(USER_ACTION_NOT_REQUIRED); setRequestUpdateOwnership weggelassen."""
        for teil in ("MODE_FULL_INSTALL","setAppPackageName(", "USER_ACTION_NOT_REQUIRED", ".commit("):
            self.assertIn(teil, self.alle, f"{teil} fehlt")
        m = re.search(r"setRequireUserAction\s*\(", self.alle)
        self.assertIsNotNone(m, "setRequireUserAction fehlt")
        davor = self.alle[max(0, m.start() - 300):m.start()]
        grenze = re.search(r"SDK_INT\s*>=\s*([\w.]+)", davor)
        self.assertIsNotNone(grenze, "setRequireUserAction ohne Abfrage der API-Stufe (API 24–30 kennen sie nicht)")
        wert = grenze.group(1)
        if re.fullmatch(r"[A-Z_][A-Z0-9_]*", wert):                     # Konstante wie LOKALES_NETZ_AB: Wert aus ihrer Deklaration
            deklaration = re.search(r"static\s+final\s+int\s+(?:\w+\s*=\s*[\w.]+\s*,\s*)*" + wert + r"\s*=\s*([\w.]+)", self.alle)
            self.assertIsNotNone(deklaration, f"Konstante {wert} nicht gefunden")
            wert = deklaration.group(1)
        self.assertIn(wert.split(".")[-1], ("31", "S"), f"setRequireUserAction ab {wert} statt ab API 31")
        self.assertNotIn("setRequestUpdateOwnership", self.alle)

    def test_paket_und_zertifikat_vor_dem_commit(self):
        """Android prüft selbst Paketname und Signaturzertifikat der APK gegen die laufende App (anders signiert: kein Commit)."""
        for teil in ("getPackageArchiveInfo(", "GET_SIGNING_CERTIFICATES", "getPackageName()"):
            self.assertIn(teil, self.alle, f"{teil} fehlt")
        self.assertRegex(self.alle, r"\.packageName\b", "Paketname der APK nicht verglichen")

    def test_status_rueckmeldung_an_python(self):
        """STATUS_PENDING_USER_ACTION startet den Bestätigungs-Intent; das Ergebnis (EXTRA_STATUS) geht an handy_start.update_ergebnis."""
        for teil in ("STATUS_PENDING_USER_ACTION", "EXTRA_STATUS", 'callAttr("update_ergebnis"'):
            self.assertIn(teil, self.alle, f"{teil} fehlt")
        self.assertRegex(self.alle, r"Intent\.EXTRA_INTENT", "Bestätigungs-Intent (Intent.EXTRA_INTENT) wird nicht gestartet")

    def test_flag_mutable_genau_einmal_und_explizit(self):
        """FLAG_MUTABLE nur für den Commit der Session (das System füllt den Status ein), mit expliziter Ziel-Klasse; sonst überall FLAG_IMMUTABLE."""
        stellen = [m.start() for m in re.finditer(r"FLAG_MUTABLE\b", self.alle)]
        self.assertEqual(len(stellen), 1, f"FLAG_MUTABLE {len(stellen)}-mal statt genau einmal")
        anweisung = self.alle[max(0, stellen[0] - 400):stellen[0]]
        self.assertRegex(anweisung, r"new Intent\(\s*\w+(?:\.this)?\s*,\s*\w+\.class\s*\)|setPackage\(\s*getPackageName\(\)\s*\)|setComponent\(",
                         "PendingIntent mit FLAG_MUTABLE nicht explizit an die eigene Klasse")
        for name in ("Widget.java", "Erinnerung.java"):
            self.assertNotRegex(_java(name), r"FLAG_MUTABLE\b", f"{name} darf nicht MUTABLE werden")

    def test_dynamischer_empfaenger_nicht_exportiert(self):
        """Wird der Ergebnis-Empfänger zur Laufzeit angemeldet, dann nur mit RECEIVER_NOT_EXPORTED."""
        for m in re.finditer(r"registerReceiver\([^;]*;", self.alle):
            self.assertIn("RECEIVER_NOT_EXPORTED", m.group(0))

    def test_kein_install_ueber_view_intent(self):
        """Bestandsschutz: Installation nur über die Session, nie ACTION_INSTALL_PACKAGE oder ein VIEW-Intent mit APK-Typ; keine androidx-Bibliothek."""
        self.assertNotIn("ACTION_INSTALL_PACKAGE", self.alle)
        self.assertNotIn("application/vnd.android.package-archive", self.alle)
        self.assertNotRegex(self.alle, r"import\s+androidx\.")

    def test_start_meldet_api_an_python(self):
        """handy_start.starten bekommt die API-Stufe des Geräts (für art still/dialog)."""
        m = re.search(r'callAttr\("starten",[^;]*;', self.haupt, re.S)
        self.assertIsNotNone(m)
        self.assertIn("SDK_INT", m.group(0), "starten bekommt Build.VERSION.SDK_INT nicht")


class HandyStartUpdate(KurzeMeldung):
    """Dünne Python-Schicht der Hülle: update_pfad() und update_ergebnis(status, text) (Schnittstelle U)."""

    def setUp(self):
        """Lädt handy_start frisch, legt einen leeren Datenordner an und zeigt HO_DATEN und den Zustand darauf."""
        self.hs = _handy_start()
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        umgebung = mock.patch.dict(os.environ, HO_DATEN=self.daten, HO_OHNE_UPDATE="1")
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.hs._zustand.update(daten=self.daten)
        from daten import update
        self.update = update

    def _bereit(self, version: str, inhalt: bytes = b"apk"):
        """Legt <daten>/update/<APK> an und liefert den Eintrag wie update.bereit."""
        os.makedirs(os.path.join(self.daten, "update"), exist_ok=True)
        with open(os.path.join(self.daten, "update", APK), "wb") as f:
            f.write(inhalt)
        return {"version": version, "datei": APK, "sha256": "0" * 64, "groesse": len(inhalt)}

    def test_starten_kennt_api_und_setzt_umgebung(self):
        """starten(..., api) setzt HO_ANDROID_API (Grundlage für art in GET /api/update)."""
        import inspect
        self.assertTrue(hasattr(self.hs, "starten"))
        self.assertIn("api", inspect.signature(self.hs.starten).parameters, "starten ohne Parameter api")
        self.assertIn("HO_ANDROID_API", _lesen(HAUPT, "python", "handy_start.py"))

    def test_update_pfad_ueber_jahreswechsel(self):
        """Jahreswechsel: bereit mit 20270101.0000 liefert den Pfad der APK im Datenordner."""
        self.assertTrue(hasattr(self.hs, "update_pfad"), "handy_start.update_pfad fehlt")
        eintrag = self._bereit("20270101.0000")
        with mock.patch.object(self.update, "bereit", create=True, return_value=eintrag):
            pfad = self.hs.update_pfad()
        self.assertEqual(os.path.normcase(os.path.abspath(pfad)), os.path.normcase(os.path.join(self.daten, "update", APK)))

    def test_update_pfad_leer_ohne_bereit(self):
        """Ohne bereites Paket (update.bereit None, z. B. 0-Byte-Datei oder falsche Prüfsumme) ist der Pfad leer."""
        self.assertTrue(hasattr(self.hs, "update_pfad"), "handy_start.update_pfad fehlt")
        self._bereit("20270101.0000", b"")
        with mock.patch.object(self.update, "bereit", create=True, return_value=None):
            self.assertEqual(self.hs.update_pfad(), "")

    def _ergebnis(self, status: int, version: str = "20280229.0000") -> dict:
        """Ruft update_ergebnis mit bereitem Paket der Version und liefert geraet.json danach (roh als Text unter "_roh")."""
        from daten import sicherung
        self.assertTrue(hasattr(self.hs, "update_ergebnis"), "handy_start.update_ergebnis fehlt")
        eintrag = self._bereit(version)
        sicherung.geraet_aendern(self.daten, update_bereit=eintrag)
        with mock.patch.object(self.update, "bereit", create=True, return_value=eintrag):
            self.hs.update_ergebnis(self.daten, status)       # die Hülle reicht nur Ordner und Status, nie den Text von Android
        g = sicherung.geraet_lesen(self.daten)
        with open(os.path.join(self.daten, sicherung.GERAET_DATEI), encoding="utf-8") as f:
            g["_roh"] = f.read()
        return g

    def test_ergebnis_hat_keinen_text_von_android(self):
        """Die Hülle gibt update_ergebnis nur Datenordner und Status: Kein Text von Android (Pfad, Skript) kann in geraet.json landen."""
        m = re.search(r'callAttr\("update_ergebnis",(.*?)\);', _alle_java(), re.S)
        self.assertIsNotNone(m, "Hülle ruft update_ergebnis nicht")
        self.assertEqual(_argumente(m.group(1)), 2)

    def test_ergebnis_erfolg_aendert_nichts(self):
        """Status 0 (Erfolg): kein Fehler, nichts abgelehnt."""
        g = self._ergebnis(STATUS_SUCCESS)
        self.assertEqual((g.get("update_fehler", ""), g.get("update_abgelehnt", "")), ("", ""))

    @BRAUCHT_A5
    def test_ergebnis_abbruch_merkt_version_schaltjahr(self):
        """Status 3 (Abbrechen im Dialog, Schaltjahr-Version 20280229.0000): fester Text abgebrochen, Version als abgelehnt gemerkt."""
        g = self._ergebnis(STATUS_ABORTED)
        self.assertEqual((g.get("update_fehler"), g.get("update_abgelehnt")), (FEHLER_ABGEBROCHEN, "20280229.0000"))

    @BRAUCHT_A5
    def test_ergebnis_sonst_android_ohne_echo(self):
        """Jeder Fehler-Status (1, 2, 4, 5, 7, unbekannt): fester Text android; der Text von Android (Pfad, Skript) landet nirgends in geraet.json."""
        for status in (STATUS_FAILURE, 2, 4, 5, 7, 99):      # -1 (PENDING_USER_ACTION) ist ein Zwischenstand, kein Ergebnis
            with self.subTest(status=status):
                g = self._ergebnis(status, "20261231.2359")
                self.assertEqual(g.get("update_fehler"), FEHLER_ANDROID)
                self.assertNotEqual(g.get("update_abgelehnt"), "20261231.2359", "nur Abbrechen merkt die Version")
                for teil in ("<script>", "/data/user", "INSTALL_FAILED"):
                    self.assertNotIn(teil, g["_roh"])


class AndroidRouteUpdate(KurzeMeldung):
    """Android-Ausschnitt der Routen von A5 (rot, bis A5 gemergt ist): art nach API, POST /api/update/installieren mit huelle, Schutz wie alle Schreibzugriffe."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner (Prüfversion, ohne Abfrage nach außen)."""
        import server
        cls.ordner = tempfile.mkdtemp()
        cls.umgebung = mock.patch.dict(os.environ, HO_OHNE_UPDATE="1")
        cls.umgebung.start()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und räumt auf."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.umgebung.stop()
        shutil.rmtree(cls.ordner, True)

    def js(self, methode, pfad, daten=None, kopf=None, api=STILL_AB_API):
        """Anfrage als Android mit API-Stufe api; Rückgabe (Status, Körper als Text)."""
        with mock.patch.dict(os.environ, HO_PLATTFORM="android", HO_ANDROID_API=str(api)):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            try:
                c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                          headers=kopf if kopf is not None else {"Content-Type": "application/json"})
                r = c.getresponse()
                return r.status, r.read().decode("utf-8", "replace")
            finally:
                c.close()

    @BRAUCHT_A5
    def test_art_nach_api_grenze_31(self):
        """API 24 und 30: dialog; 31 (Grenze) und 37: still. Die Antwort nennt keinen Pfad.
        Der Signatur-Schlüssel kommt erst beim Bau in die App, ohne ihn gilt "link"; darum hier als vorhanden angenommen."""
        from daten import update
        for api, art in ((24, "dialog"), (30, "dialog"), (31, "still"), (37, "still")):
            with self.subTest(api=api), mock.patch.object(update, "kann_selbst", create=True, return_value=True):
                s, text = self.js("GET", "/api/update", api=api)
                self.assertEqual((s, json.loads(text).get("art")), (200, art))
                self.assertNotIn(self.ordner, text)

    @BRAUCHT_A5
    def test_installieren_ohne_bereit_409(self):
        """Ohne bereites Paket: 409 mit festem Text, kein Pfad, kein huelle."""
        from daten import update
        with mock.patch.object(update, "bereit", create=True, return_value=None):
            s, text = self.js("POST", "/api/update/installieren", {})
        self.assertEqual(s, 409)
        self.assertIn("fehler", json.loads(text))
        self.assertNotIn("huelle", text)
        self.assertNotIn(self.ordner, text)

    @BRAUCHT_A5
    def test_installieren_android_reicht_an_huelle(self):
        """Mit bereitem Paket antwortet Android {"ok": true, "huelle": true}; der Pfad bleibt in der Hülle."""
        from daten import update
        eintrag = {"version": "20270101.0000", "datei": APK, "sha256": "0" * 64, "groesse": 3}
        with mock.patch.object(update, "bereit", create=True, return_value=eintrag):
            s, text = self.js("POST", "/api/update/installieren", {})
        self.assertEqual((s, json.loads(text)), (200, {"ok": True, "huelle": True}))
        self.assertNotIn(self.ordner, text)

    def test_installieren_nur_json_und_eigene_seite(self):
        """Ohne JSON-Kopf oder von einer fremden Seite: abgelehnt (kein 200, kein huelle), Meldung ohne Echo der Eingabe."""
        from daten import update
        eintrag = {"version": "20270101.0000", "datei": APK, "sha256": "0" * 64, "groesse": 3}
        fremd = {"Content-Type": "application/json", "Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"}
        for kopf in ({"Content-Type": "text/plain"}, fremd):
            with self.subTest(kopf=kopf), mock.patch.object(update, "bereit", create=True, return_value=eintrag):
                s, text = self.js("POST", "/api/update/installieren", {"x": "<script>echo</script>"}, kopf)
                self.assertIn(s, (400, 403, 415))
                self.assertNotIn("huelle", text)
                self.assertNotIn("<script>", text)


class HuellenFunde(KurzeMeldung):
    """Android-Funde aus der Debugging-Runde 08.12.2026 (Nr. 1, 3, 6, 7, 8, 9, 10, 11, 13), je als Quelltext-Test.
    Geprüft wird die Methode samt den eigenen Methoden, die sie aufruft (Aufteilung in kleine Funktionen bleibt frei)."""

    def setUp(self):
        """Liest MainActivity, Widget, Erinnerung, Wolke ohne Kommentare."""
        self.haupt = _java("MainActivity.java")
        self.widget = _java("Widget.java")
        self.erinnerung = _java("Erinnerung.java")
        self.wolke = _java("Wolke.java")

    def test_1_kurzbefehl_nicht_ueber_exportierte_activity(self):
        """Fund 1: Eine fremde App darf per KURZBEFEHL nicht buchen. Erlaubt: nicht exportierter activity-alias als Ziel von Shortcuts und Widget,
        den die Hülle an getComponent() erkennt, oder dynamische Shortcuts mit einem Geheimnis je Installation (zweites Extra)."""
        komponenten = _komponenten()
        datei = os.path.join(HAUPT, "res", "xml", "shortcuts.xml")
        ziele = [e.get(ANDROID_NS + "targetClass") for e in ET.parse(datei).getroot().iter("intent")] if os.path.exists(datei) else []
        exportiert = [z for z in ziele if z not in komponenten or komponenten[z].get(ANDROID_NS + "exported") != "false"]
        self.assertEqual(exportiert, [], "statische Kurzbefehle zielen auf eine exportierte Komponente")
        merken = _mit_aufrufen(self.haupt, "kurzbefehlMerken")
        self.assertTrue(merken, "kurzbefehlMerken fehlt")
        alias = bool(ziele) and "getComponent()" in self.haupt
        geheimnis = re.search(r"\b(?:set|add)DynamicShortcuts\b", self.haupt + self.widget) is not None \
            and len(re.findall(r"\bget\w*Extra\(", merken)) >= 2
        self.assertTrue(alias or geheimnis, "weder Alias (getComponent) noch Geheimnis je Installation geprüft")

    def test_1_widget_zielt_nicht_auf_exportierte_activity(self):
        """Fund 1: Jeder Kurzbefehl-Intent des Widgets geht an den nicht exportierten Alias (oder trägt ein zweites Extra), nicht an MainActivity.class."""
        anweisungen = [a for a in self.widget.split(";") if "KURZBEFEHL" in a]
        self.assertTrue(anweisungen, "Widget baut keinen Kurzbefehl-Intent")
        for a in anweisungen:
            self.assertTrue("MainActivity.class" not in a or a.count("putExtra(") >= 2,
                            "Widget-Kurzbefehl zielt weiter auf die exportierte MainActivity")

    def test_3_startfehler_zeigt_meldung_mit_neustart(self):
        """Fund 3: Scheitert der Start, zeigt die Hülle start_fehler dauerhaft (nicht nur als Toast) und bietet einen Neustart der Activity."""
        stellen = [m.start() for m in re.finditer(r"start_fehler", self.haupt)]
        ausser_toast = [i for i in stellen if "Toast.makeText" not in self.haupt[self.haupt.rfind(";", 0, i):i]]
        self.assertTrue(ausser_toast, "start_fehler nur als kurzer Toast, die Ladeseite bleibt stehen")
        self.assertRegex(self.haupt, r"recreate\(\)|makeRestartActivityTask|startActivity\(\s*getIntent\(\)\s*\)", "kein Neustart der Activity")
        for i in ausser_toast:
            self.assertNotRegex(self.haupt[i - 300:i + 300], r"e\.getMessage\(\)|e\.toString\(\)|getStackTrace", "Details der Ausnahme in der Meldung")

    def test_6_webview_wird_freigegeben(self):
        """Fund 6: onDestroy gibt den WebView mit destroy() frei (nur wenn es ihn gibt; bei zu alter WebView ist web null)."""
        rumpf = _mit_aufrufen(self.haupt, "onDestroy")
        self.assertIn("web.destroy()", rumpf, "onDestroy mit web.destroy() fehlt")
        self.assertRegex(rumpf, r"web\s*!=\s*null|null\s*!=\s*web")

    def test_7_ziel_zum_speichern_ueberlebt_neuaufbau(self):
        """Fund 7: zuSpeichern in onSaveInstanceState sichern und zurückholen; fehlt es, leere Datei löschen und nicht_gespeichert zeigen."""
        self.assertIn("zuSpeichern", _mit_aufrufen(self.haupt, "onSaveInstanceState"), "zuSpeichern wird nicht gesichert")
        self.assertRegex(self.haupt, r"zuSpeichern\s*=\s*\w+\.getString\(", "zuSpeichern wird nicht zurückgeholt")
        ergebnis = _mit_aufrufen(self.haupt, "onActivityResult")
        self.assertIn("deleteDocument", ergebnis, "leere Zieldatei bleibt liegen")
        self.assertIn("nicht_gespeichert", ergebnis)

    def test_8_link_ohne_browser_stuerzt_nicht_ab(self):
        """Fund 8: Wiki, Issues, Quelltext, APK ohne Browser: ActivityNotFoundException abgefangen."""
        rumpf = _mit_aufrufen(self.haupt, "shouldOverrideUrlLoading")
        self.assertIn("ACTION_VIEW", rumpf)
        self.assertIn("ActivityNotFoundException", rumpf)

    def test_9_renderer_weg_beendet_app_nicht(self):
        """Fund 9: onRenderProcessGone baut den WebView neu (einrichten) und gibt true zurück, sonst beendet Android den ganzen Prozess."""
        rumpf = _mit_aufrufen(self.haupt, "onRenderProcessGone")
        self.assertTrue(rumpf, "onRenderProcessGone fehlt")
        self.assertIn("return true", rumpf)
        self.assertRegex(rumpf, r"einrichten\(\)|new WebView\(|recreate\(\)", "kein Neuaufbau des WebViews")

    def test_10_erinnerung_mit_gesamtfrist(self):
        """Fund 10: Kein blankes Warten auf START_SPERRE vor der Erinnerung; die Restzeit geht als sechstes Argument an vor_erinnerung (heute 5)."""
        rumpf = _mit_aufrufen(self.erinnerung, "onReceive")
        self.assertIn("goAsync()", rumpf)
        frist = re.search(r"GESAMT_FRIST_MS\s*=\s*([\d_]+)L?\s*;", self.erinnerung)
        self.assertIsNotNone(frist, "keine Gesamtfrist für den Empfänger")
        self.assertLess(int(frist.group(1).replace("_", "")), ANDROID_EMPFAENGER_MS, "Gesamtfrist nicht unter der Grenze von Android")
        self.assertRegex(rumpf, r"\.join\([^;]*GESAMT_FRIST_MS[^;]*elapsedRealtime\(\)\s*-\s*anfang", "Warten auf Sperre und Sync nicht ab onReceive begrenzt")
        self.assertRegex(rumpf, r"finally\s*\{\s*offen\.finish\(\)", "finish() nicht in jedem Fall")

    def test_10_argumente_zaehlen(self):
        """Prüft den Argumentzähler (test_ergebnis_hat_keinen_text_von_android) an einem Aufruf-Muster der Hülle: verschachtelte Klammern und Kommas in Zeichenketten zählen nicht."""
        self.assertEqual(_argumente(' new File(c.getFilesDir(), "daten").getPath(), "a,b", x ? "" : W.u(c).getPath(), W.art(o), ue'), 5)

    def test_11_hochladen_erst_teil_dann_umbenennen(self):
        """Fund 11: Hochladen in den Cloud-Ordner schreibt erst unter .teil und benennt dann um (renameDocument)."""
        rumpf = _mit_aufrufen(self.wolke, "uebertragen")
        self.assertIn("renameDocument", rumpf)
        self.assertRegex(self.wolke, r'TEIL\s*=\s*"\.teil"')
        self.assertRegex(rumpf, r'(?:createDocument|anlegen)\([^;]*\+\s*TEIL\)', "Hochladen legt keine .teil-Datei an")

    def test_13_alte_ordnerfreigabe_zurueckgeben(self):
        """Fund 13: Bei neuer Ordnerwahl gibt die App die alte dauerhafte Freigabe zurück."""
        self.assertIn("releasePersistableUriPermission", _mit_aufrufen(self.haupt, "onActivityResult"))


class BauPruefVersionCode(KurzeMeldung):
    """Nachweis N -> N+1 braucht zwei Prüfbauten mit steigendem versionCode (Schnittstelle U)."""

    def test_pruef_version_code_einstellbar(self):
        """build.gradle nimmt -PpruefVersionCode an."""
        self.assertIn("pruefVersionCode", _lesen(HAUPT, "..", "..", "build.gradle"))


if __name__ == "__main__":
    unittest.main()
