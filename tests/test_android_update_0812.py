# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Android, Auftrag 08.12.2026: Selbst-Update der Hülle (A6, Schnittstelle U in tasks/schnittstelle-update.md, Beleg doku/update-beleg-0812)
und die Funde der Hüllen-Prüfung (Nr. 1, 3, 6, 7, 8, 9, 10, 11, 13).

Quelltext-Prüfungen der Java-Hülle (kein Android im Testlauf) und echte Aufrufe der dünnen Python-Brücke in handy_start.py."""
import base64
import os
import re
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _block, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = (HAUPT, "java", "de", "zeiterfassung", "app")
GRADLE = os.path.join(HAUPT, "..", "..", "build.gradle")
ALLES_BAUEN = os.path.join(HAUPT, "..", "..", "..", "..", "..", "alles_bauen.py")
sys.path.insert(0, os.path.join(HAUPT, "python"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import handy_start  # noqa: E402
from daten import sicherung, update  # noqa: E402


def _java(name: str) -> str:
    """Java-Datei der Hülle ohne Kommentare."""
    return _ohne_kommentare(_lesen(*JAVA, name))


def _alle_java() -> str:
    """Alle Java-Dateien der Hülle ohne Kommentare, hintereinander."""
    ordner = os.path.join(*JAVA)
    return "\n".join(_java(n) for n in sorted(os.listdir(ordner)) if n.endswith(".java"))


class UpdateManifest(unittest.TestCase):
    """Rechte laut Beleg: still nur mit beiden Rechten; Ergebnis kommt an einen nicht exportierten Empfänger."""

    def setUp(self):
        """Liest das Manifest."""
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")

    def test_beide_rechte(self):
        rechte = re.findall(r'<uses-permission android:name="([^"]+)"', self.manifest)
        self.assertIn("android.permission.REQUEST_INSTALL_PACKAGES", rechte)
        self.assertIn("android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION", rechte)

    def test_empfaenger_nicht_exportiert_ohne_filter(self):
        empfaenger = self.manifest.split('android:name=".Update$Ergebnis"')[1].split("/>")[0]
        self.assertIn('android:exported="false"', empfaenger)
        self.assertNotIn("<intent-filter", empfaenger)


class UpdateHuelle(unittest.TestCase):
    """Update.java: Session nur nach Prüfung von Paketname und Zertifikat, still ab API 31, ohne Update-Eigentümerschaft."""

    def setUp(self):
        """Liest Update.java und MainActivity.java ohne Kommentare."""
        self.update = _java("Update.java")
        self.haupt = _java("MainActivity.java")

    def test_ohne_update_eigentuemerschaft(self):
        self.assertNotIn("setRequestUpdateOwnership", _alle_java())

    def test_session_still_ab_api_31(self):
        self.assertIn("PackageInstaller.SessionParams.MODE_FULL_INSTALL", self.update)
        self.assertIn("setAppPackageName(c.getPackageName())", self.update)
        self.assertRegex(self.update, r"SDK_INT >= STILL_AB\) \{\s*p\.setRequireUserAction\(PackageInstaller\.SessionParams\.USER_ACTION_NOT_REQUIRED\)")
        self.assertIn("static final int STILL_AB = 31;", self.update)

    def test_pruefung_vor_der_session(self):
        rumpf = _rumpf(self.update, "static boolean installieren(")
        self.assertLess(rumpf.index("passt(c, datei)"), rumpf.index("openSession("))
        passt = _rumpf(self.update, "static boolean passt(")
        self.assertIn("getPackageArchiveInfo(", passt)
        self.assertIn("c.getPackageName().equals(", passt)
        self.assertIn("GET_SIGNING_CERTIFICATES", passt)

    def test_rueckfall_auf_signatures_ab_api_28(self):
        """API 28/29: ob getPackageArchiveInfo dort signingInfo füllt, ist nicht belegt; darum danach GET_SIGNATURES (Prüfung Runde 1)."""
        passt = _rumpf(self.update, "static boolean passt(")
        self.assertRegex(passt, r"GET_SIGNING_CERTIFICATES,\s*PackageManager\.GET_SIGNATURES")
        self.assertIn("SDK_INT >= SIGNING_INFO_AB && p.signingInfo != null", _rumpf(self.update, "private static Set<String> zertifikate("))

    def test_android_stufen_als_konstanten(self):
        """Prüfung Runde 3: Android-Stufen stehen als Konstanten (CLAUDE.md: Zahlen als Konstanten), keine feste Zahl im Vergleich mit SDK_INT."""
        self.assertIn("static final int SIGNING_INFO_AB = 28;", self.update)
        self.assertIn("static final int PARCELABLE_TYP_AB = 33;", self.update)
        self.assertNotRegex(self.update, r"SDK_INT\s*[<>]=?\s*\d")

    def test_flag_mutable_nur_hier_und_explizit(self):
        self.assertEqual(_alle_java().count("FLAG_MUTABLE"), 1)
        zeile = next(z for z in self.update.splitlines() if "FLAG_MUTABLE" in z)
        self.assertIn("Ergebnis.class", self.update.split("FLAG_MUTABLE")[0].rsplit("PendingIntent.getBroadcast(", 1)[1] + zeile)

    def test_bestaetigung_bei_pending_user_action(self):
        rumpf = _rumpf(self.update, "        public void onReceive(Context c, Intent i) {")
        self.assertIn("STATUS_PENDING_USER_ACTION", rumpf)
        self.assertIn("Intent.EXTRA_INTENT", rumpf)
        self.assertIn('"update_ergebnis"', self.update)

    def test_erlaubnis_ab_api_26(self):
        self.assertRegex(self.update, r"SDK_INT < ERLAUBNIS_AB \|\| c\.getPackageManager\(\)\.canRequestPackageInstalls\(\)")
        self.assertIn("static final int ERLAUBNIS_AB = 26;", self.update)
        self.assertIn("ACTION_MANAGE_UNKNOWN_APP_SOURCES", self.update)
        self.assertIn('Uri.fromParts("package", ', self.update)

    def test_bruecke_ohne_pfad_argument(self):
        for methode in ("public void updateInstallieren()", "public boolean updateErlaubt()", "public void updateErlaubnisOeffnen()"):
            self.assertIn(methode, self.haupt)
        self.assertNotRegex(self.haupt, r"public \w+ update\w+\(\s*String")

    def test_bruecke_nur_fuer_eigene_seite(self):
        rumpf = _rumpf(self.haupt, "            public void updateInstallieren() {")
        self.assertIn("eigeneSeite()", rumpf)

    def test_beim_start_installieren(self):
        """E4 a: nach dem Start des Dienstes; Python kennt die abgelehnte Version (beim_start=True)."""
        rumpf = _rumpf(self.haupt, "protected void onCreate(")
        self.assertIn('updateBeimStart(modul)', rumpf)
        self.assertIn('callAttr("update_pfad", true)', _rumpf(self.haupt, "private void updateBeimStart(PyObject modul) {"))

    def test_nicht_bei_kurzbefehl_neuaufbau_oder_selbsttest(self):
        """Ab Android 12 beendet das Update die App sofort: Ein Kurzbefehl (Kommen, Gehen) ginge verloren; ein Neuaufbau ist kein Start."""
        rumpf = _rumpf(self.haupt, "protected void onCreate(")
        self.assertIn("final boolean updateJetzt = zustand == null && kurzbefehlOffen == null && !selbsttest;", rumpf)
        self.assertIn("if (updateJetzt) {", rumpf)
        self.assertLess(rumpf.index("if (updateJetzt) {"), rumpf.index("updateBeimStart(modul)"))

    def test_api_an_python(self):
        self.assertRegex(_rumpf(self.haupt, "protected void onCreate("), r'"android", neu\.toString\(\), android\.os\.Build\.VERSION\.SDK_INT\)')


class FundSelbsttestFremd(unittest.TestCase):
    """Härtung S4 (Bericht I7): Die Launcher-Activity ist exportiert. Das Extra „selbsttest“ unterdrückt das Update beim Start;
    es gilt darum nur in Debug- und Prüfbauten (Emulator-Bau von alles_bauen.py oder ungestempelte Prüfversion), sonst wird es übergangen."""

    def test_extra_nur_in_pruefbauten(self):
        rumpf = _rumpf(_java("MainActivity.java"), "private static boolean selbsttestGewuenscht(Intent i) {")
        self.assertRegex(rumpf, r"if \(!\(BuildConfig\.DEBUG \|\| BuildConfig\.PRUEFBAU\)\) \{\s*return false;")

    def test_pruefbau_nur_emulator_oder_pruefversion(self):
        gradle = _lesen(GRADLE)
        self.assertIn(r'buildConfigField "boolean", "PRUEFBAU", String.valueOf(project.hasProperty("emulator") || !(appVersion ==~ /\d{8}\.\d{4}/))', gradle)

    @unittest.skipUnless(os.path.isfile(ALLES_BAUEN), "nur im Quellprojekt (die Weitergabe hat kein alles_bauen.py)")
    def test_alles_bauen_nutzt_emulator_bau(self):
        """Der Selbsttest von alles_bauen.py setzt das Extra und installiert dafür den Emulator-Bau (-Pemulator)."""
        bauen = _lesen(ALLES_BAUEN)
        self.assertIn('["-Pemulator"]', bauen)
        self.assertIn('"--ez", "selbsttest", "true"', bauen)


class PruefVersionCode(unittest.TestCase):
    """build.gradle: Prüfbauten bekommen per -PpruefVersionCode eine eigene Nummer (Nachweis N -> N+1)."""

    def test_eigenschaft(self):
        gradle = _lesen(GRADLE)
        self.assertIn('project.findProperty("pruefVersionCode")', gradle)


class HandyStartUpdate(unittest.TestCase):
    """handy_start.py: dünne Brücke zu daten.update (dessen paket_pfad und scheitern, keine eigene Logik), nur feste Regeln."""

    def setUp(self):
        """Wegwerf-Datenordner mit geraet.json; daten.update echt, nur bereit() liefert self.bereit (Größe und SHA-256 prüft test_update*)."""
        self.ordner = tempfile.TemporaryDirectory()
        self.daten = self.ordner.name
        sicherung.geraet_aendern(self.daten, update_bereit={"version": "20261209.0300", "datei": "Zeiterfassung-Android.apk", "sha256": "0" * 64, "groesse": 1})
        self.bereit = {"version": "20261209.0300", "datei": "Zeiterfassung-Android.apk", "sha256": "0" * 64, "groesse": 1}
        self.flicken = [mock.patch.object(update, "bereit", lambda daten, mit_summe=True: self.bereit),
                        mock.patch.dict(handy_start._zustand, {"daten": self.daten}, clear=True)]
        for f in self.flicken:
            f.start()

    def tearDown(self):
        """Flicken zurück, Ordner weg."""
        for f in reversed(self.flicken):
            f.stop()
        self.ordner.cleanup()

    def test_pfad_der_bereiten_datei(self):
        self.assertEqual(handy_start.update_pfad(), os.path.join(self.daten, "update", "Zeiterfassung-Android.apk"))

    def test_ohne_bereites_paket_leer(self):
        self.bereit = None
        self.assertEqual(handy_start.update_pfad(), "")

    def test_dateiname_ohne_pfad(self):
        """Nur ein Dateiname im Ordner update/, nie ein Pfad aus geraet.json (Härtung, Prüfung 08.12.2026): das echte bereit() lehnt ihn ab."""
        self.flicken[0].stop()
        self.flicken = self.flicken[1:]
        for name in ("../zeiterfassung.db", "/data/x.apk", "a/b.apk", ""):
            sicherung.geraet_aendern(self.daten, update_bereit={**self.bereit, "datei": name})
            self.assertEqual(handy_start.update_pfad(), "", name)

    def test_vor_dem_start_leer(self):
        handy_start._zustand.clear()
        self.assertEqual(handy_start.update_pfad(), "")

    def test_abgelehnte_version_beim_start_nicht(self):
        sicherung.geraet_aendern(self.daten, update_abgelehnt="20261209.0300")
        self.assertEqual(handy_start.update_pfad(True), "")
        self.assertNotEqual(handy_start.update_pfad(False), "")        # „Jetzt installieren“ fragt trotzdem

    def test_erfolg_aendert_nichts(self):
        handy_start.update_ergebnis(self.daten, 0)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g.get("update_fehler", ""), g.get("update_abgelehnt", "")), ("", ""))

    def test_abbruch_merkt_version(self):
        handy_start.update_ergebnis(self.daten, handy_start.UPDATE_ABGEBROCHEN)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"]), ("Installation abgebrochen.", "20261209.0300"))

    def test_anderer_fehler_fester_text(self):
        handy_start.update_ergebnis(self.daten, 1)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual(g["update_fehler"], "Android hat die Installation abgelehnt.")
        self.assertEqual(g.get("update_abgelehnt", ""), "")

    def test_anderer_fehler_wie_scheitern(self):
        """Abgelehnt gilt wie update.scheitern(daten, "android"): Version bleibt erlaubt, der nächste Ladeversuch erst morgen (nicht jeder Start)."""
        handy_start.update_ergebnis(self.daten, 1)
        self.assertEqual(sicherung.geraet_lesen(self.daten).get("update_ladeversuch"), date.today().isoformat())

    def test_anderer_fehler_raeumt_auf(self):
        """Abgelehnt (fremde Signatur, Session-Fehler): Paket weg, damit die Hülle es nicht bei jedem Start neu prüft; morgen lädt sie neu."""
        apk = os.path.join(self.daten, "update", "Zeiterfassung-Android.apk")
        os.makedirs(os.path.dirname(apk))
        with open(apk, "wb") as f:
            f.write(b"x")
        handy_start.update_ergebnis(self.daten, 1)
        self.assertIsNone(sicherung.geraet_lesen(self.daten).get("update_bereit"))
        self.assertFalse(os.path.exists(apk))

    def test_abbruch_behaelt_paket(self):
        """Abbruch im Dialog: „Jetzt installieren“ braucht das Paket weiter."""
        handy_start.update_ergebnis(self.daten, handy_start.UPDATE_ABGEBROCHEN)
        self.assertIsNotNone(sicherung.geraet_lesen(self.daten).get("update_bereit"))

    def test_bereit_ohne_version(self):
        """Ein Eintrag ohne version wirft beim Start keinen KeyError (Java fing ihn ab, das Update fiel still aus) und ist nicht die abgelehnte Version."""
        self.bereit = {"datei": "Zeiterfassung-Android.apk"}
        sicherung.geraet_aendern(self.daten, update_bereit=self.bereit, update_abgelehnt="20261209.0300")
        self.assertEqual(handy_start.update_pfad(True), os.path.join(self.daten, "update", "Zeiterfassung-Android.apk"))

    def test_installiert_melden_beim_start(self):
        """Neue Fassung läuft: update.installiert_melden räumt auf und merkt die Version (Hinweis „Neue Version installiert“, E4 a)."""
        aufrufe = []
        with mock.patch.object(update, "installiert_melden", aufrufe.append):
            handy_start._update_melden(self.daten)
        self.assertEqual(aufrufe, [self.daten])
        with open(handy_start.__file__, encoding="utf-8") as f:
            quelle = f.read()
        self.assertIn("_update_melden(daten)", quelle.split("def _starten(")[1].split("\ndef ")[0])

    def test_installiert_melden_fehler_haelt_start_nicht_an(self):
        def kaputt(daten):
            """Ersatz, der beim Schreiben scheitert."""
            raise OSError("voll")
        with mock.patch.object(update, "installiert_melden", kaputt):
            handy_start._update_melden(self.daten)

    def test_api_in_der_umgebung(self):
        with mock.patch.object(handy_start, "_starten", return_value=1), mock.patch.dict(os.environ):
            handy_start.starten(self.daten, "", "", "lokal", None, "android", "", 31)
            self.assertEqual(os.environ["HO_ANDROID_API"], "31")


class FundKurzbefehl(unittest.TestCase):
    """Fund 1: Kurzbefehle nur über einen nicht exportierten activity-alias; der exportierte Launcher-Eintrag bucht nie."""

    def setUp(self):
        """Liest Manifest, Kurzbefehle, Widget und MainActivity."""
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.haupt = _java("MainActivity.java")

    def test_alias_nicht_exportiert(self):
        alias = self.manifest.split("<activity-alias")[1].split("</activity-alias>")[0]
        self.assertIn('android:name=".Kurzbefehl"', alias)
        self.assertIn('android:targetActivity=".MainActivity"', alias)
        self.assertIn('android:exported="false"', alias)

    def test_ziele_sind_der_alias(self):
        xml = _lesen(HAUPT, "res", "xml", "shortcuts.xml")
        self.assertEqual(xml.count('android:targetClass="de.zeiterfassung.app.Kurzbefehl"'), xml.count("<shortcut\n"))
        widget = _rumpf(_java("Widget.java"), "static PendingIntent kurzbefehl(")   # auch die Knöpfe der Benachrichtigung (Uhrmeldung)
        self.assertIn("MainActivity.KURZBEFEHL_ZIEL", widget)

    def test_nur_ueber_den_alias(self):
        merken = _rumpf(self.haupt, "private void kurzbefehlMerken(Intent i) {")
        self.assertIn("KURZBEFEHL_ZIEL.equals(", merken)
        self.assertIn('static final String KURZBEFEHL_ZIEL = "de.zeiterfassung.app.Kurzbefehl"', self.haupt)


class FundStartFehler(unittest.TestCase):
    """Fund 3: Startfehler zeigt eine Meldung mit „Erneut versuchen“ statt einer endlosen Ladeseite."""

    def test_meldung_mit_knopf(self):
        haupt = _java("MainActivity.java")
        fang = _rumpf(haupt, "protected void onCreate(").split("} catch (Exception e) {")[1]
        self.assertIn("startFehlerZeigen()", fang)
        zeigen = _rumpf(haupt, "private void startFehlerZeigen() {")
        self.assertIn("R.string.start_fehler", zeigen)
        self.assertIn("R.string.erneut_versuchen", zeigen)
        self.assertIn("recreate()", zeigen)
        self.assertIn('<string name="erneut_versuchen">', _lesen(HAUPT, "res", "values", "strings.xml"))


class FundLebenszyklus(unittest.TestCase):
    """Funde 6, 7, 9: kein Neuaufbau bei Fenstergröße und Tastatur, WebView freigeben, Speichern-Ziel überlebt, Renderer-Ende ohne Absturz."""

    def setUp(self):
        """Liest MainActivity und Manifest."""
        self.haupt = _java("MainActivity.java")
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")

    def test_config_changes(self):
        werte = re.search(r'android:configChanges="([^"]+)"', self.manifest)[1].split("|")
        for wert in ("orientation", "screenSize", "keyboardHidden", "uiMode", "screenLayout", "smallestScreenSize", "density", "keyboard",
                     "navigation", "fontScale"):
            self.assertIn(wert, werte)
        for wert in ("locale", "layoutDirection"):                      # Sprachwechsel baut neu auf, onCreate stellt wieder Deutsch ein
            self.assertNotIn(wert, werte)

    def test_on_destroy(self):
        rumpf = _rumpf(self.haupt, "protected void onDestroy() {")
        self.assertIn("web.destroy()", rumpf)
        self.assertIn("web != null", rumpf)

    def test_speichern_ziel_gesichert(self):
        self.assertIn("ZU_SPEICHERN", _rumpf(self.haupt, "protected void onSaveInstanceState(Bundle zustand) {"))
        self.assertIn("zustand.getString(ZU_SPEICHERN)", _rumpf(self.haupt, "protected void onCreate("))

    def test_speichern_wartet_auf_zugang(self):
        """Nach Neuaufbau oder Prozesstod kommt onActivityResult vor dem Start-Faden: Speichern wartet, bis das Geheimnis da ist (Prüfung Runde 1)."""
        start = _rumpf(self.haupt, "protected void onCreate(")
        self.assertLess(start.index("zugang = modul.callAttr(\"zugang\")"), start.index("dienstBereit.countDown()"))
        speichern = _rumpf(self.haupt, "private void speichern(")
        self.assertLess(speichern.index("dienstBereit.await("), speichern.index("ho_zugang="))

    def test_speichern_nur_an_eigene_adresse(self):
        """Prüfung Runde 3: Das Ziel aus dem gesicherten Zustand stammt aus dem alten Prozess; lief der Dienst danach auf einem anderen Anschluss,
        ginge das Geheimnis an einen fremden Dienst. Darum nach dem Warten Quelle gegen die eigene Adresse prüfen, und die Adresse steht vor dem Signal."""
        start = _rumpf(self.haupt, "protected void onCreate(")
        self.assertLess(start.index("eigeneAdresse = \"http://127.0.0.1:\""), start.index("dienstBereit.countDown()"))
        speichern = _rumpf(self.haupt, "private void speichern(")
        self.assertLess(speichern.index("dienstBereit.await("), speichern.index("!quelle.startsWith(eigeneAdresse)"))
        self.assertLess(speichern.index("!quelle.startsWith(eigeneAdresse)"), speichern.index("ho_zugang="))

    def test_sprache_bleibt_deutsch_mit_neuaufbau(self):
        """Nachbessern Runde 4: locale steht nicht in configChanges; ein Sprachwechsel baut die Activity neu auf, und onCreate stellt vor dem
        WebView wieder Deutsch ein. onConfigurationChanged braucht es darum nicht."""
        self.assertIn("deutschEinstellen();", _rumpf(self.haupt, "protected void onCreate("))
        self.assertNotIn("deutschEinstellen()", _rumpf(self.haupt, "public void onConfigurationChanged(Configuration neu) {"))

    def test_schriftgroesse_ohne_neuaufbau(self):
        """Prüfung Runde 3 (Emulator API 37): fontScale steht in configChanges; der WebView übernimmt die Schriftgröße nur beim Anlegen
        (Kaltstart 1,3: 16,9 px, zur Laufzeit blieb es bei 13 px). Darum setzt onConfigurationChanged den Textzoom selbst, vor dem Vergleich der Nachtmaske."""
        rumpf = _rumpf(self.haupt, "public void onConfigurationChanged(Configuration neu) {")
        self.assertIn("setTextZoom(Math.round(neu.fontScale * PROZENT))", rumpf)
        self.assertIn("web != null", rumpf)
        self.assertLess(rumpf.index("setTextZoom("), rumpf.index("if (nacht == fensterNacht)"))

    def test_leere_datei_entfernt(self):
        ergebnis = _rumpf(self.haupt, "protected void onActivityResult(")
        self.assertIn("zielAufraeumen(uri, false)", ergebnis)
        self.assertIn("zielAufraeumen(ziel, beschrieben)", _rumpf(self.haupt, "private void speichern("))
        self.assertIn("DocumentsContract.deleteDocument(", _rumpf(self.haupt, "private void zielAufraeumen(Uri ziel, boolean beschrieben) {"))

    def test_vorhandene_datei_bleibt(self):
        """Prüfung Runde 2: Mit „Speichern unter“ kann die Person eine vorhandene Datei wählen. Scheitert der Lauf, bevor der Schreibstrom offen ist,
        ist sie noch unverändert und darf nicht gelöscht werden: löschen nur nach geöffnetem Strom oder bei Größe 0 (unbekannt zählt nicht als leer)."""
        speichern = _rumpf(self.haupt, "private void speichern(")
        self.assertLess(speichern.index('openOutputStream(ziel, "wt")'), speichern.index("beschrieben = true"))
        self.assertLess(speichern.index("beschrieben = true"), speichern.index("kopieren(ein, aus)"))
        self.assertLess(speichern.index("aus == null"), speichern.index("beschrieben = true"))   # ohne Strom ist die Datei unberührt
        aufraeumen = _rumpf(self.haupt, "private void zielAufraeumen(Uri ziel, boolean beschrieben) {")
        self.assertLess(aufraeumen.index("!beschrieben && !leer(ziel)"), aufraeumen.index("deleteDocument("))
        leer = _rumpf(self.haupt, "private boolean leer(Uri ziel) {")
        self.assertIn("DocumentsContract.Document.COLUMN_SIZE", leer)
        self.assertIn("isNull(", leer)
        self.assertNotIn("leereDateiEntfernen", self.haupt)

    def test_zurueck_ohne_webview(self):
        """Prüfung Runde 2: Nach der Renderer-Schleife ist web null; eine noch angemeldete Zurück-Geste (ab Android 13) darf dann nicht abstürzen.
        startFehlerZeigen meldet sie ab, zurueckAktualisieren und die Geste prüfen auf null."""
        self.assertIn("zurueckAktualisieren()", _rumpf(self.haupt, "private void startFehlerZeigen() {"))
        rumpf = _rumpf(self.haupt, "private void zurueckAktualisieren() {")
        self.assertIn("boolean kann = kannZurueck();", rumpf)
        self.assertIn("if (kannZurueck())", rumpf)
        self.assertIn("if (web == null || eigeneAdresse.isEmpty()) {", _rumpf(self.haupt, "private boolean kannZurueck() {"))

    def test_renderer_ende(self):
        rumpf = _block(self.haupt, "public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail grund) {")
        self.assertIn("v.destroy()", rumpf)
        self.assertIn("web = null", rumpf)
        self.assertIn("recreate()", rumpf)
        self.assertIn("return true", rumpf)

    def test_renderer_absturz_ohne_schleife(self):
        """Stürzt der Renderer zweimal kurz hintereinander ab, kommt die Meldung mit „Erneut versuchen“ statt endloser Neuaufbauten (Prüfung Runde 1).
        Der Zeitpunkt ist statisch, weil recreate() eine neue Activity baut."""
        rumpf = _block(self.haupt, "public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail grund) {")
        self.assertIn("grund.didCrash()", rumpf)
        self.assertIn("startFehlerZeigen()", rumpf)
        self.assertRegex(self.haupt, r"private static long letzterRendererAbsturz")
        self.assertIn("static final long RENDERER_SCHLEIFE_MS", self.haupt)


class UpdateOberflaeche(unittest.TestCase):
    """Prüfung Runde 2: Die Oberfläche nutzt die Brücke ganz: Erlaubnis-Hinweis mit „Einstellung öffnen“ und der Rückruf updateAntwort."""

    def setUp(self):
        """Liest darstellung.js, anlauf.js, die Seite „Über die App“ und die Übersicht."""
        web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")
        self.darstellung = _lesen(web, "darstellung.js")
        self.anlauf = _lesen(web, "anlauf.js")
        self.ueber = _lesen(web, "seiten", "einstellungen_ueber.js")          # Karte „Neue Version“ seit 09.12.2026 (U11)
        self.start = _lesen(web, "seiten", "start.js")

    def test_rueckruf_global(self):
        """Die Hülle ruft updateAntwort auf jeder Seite, darum steht sie im immer geladenen darstellung.js."""
        self.assertRegex(self.darstellung, r"(?m)^function updateAntwort\(ok\) \{")

    def test_hinweis_und_knopf(self):
        self.assertIn("„Unbekannte Apps installieren“", self.darstellung)
        self.assertIn("updateErlaubt?.()", self.darstellung)
        self.assertIn('kl("updateErlaubnisOeffnen")', self.darstellung)
        self.assertIn("updateErlaubnisOeffnen", self.anlauf.split("const AKTIONEN = {")[1].split("};")[0])
        self.assertIn('beimSichtwechsel(updateErlaubnisPruefen)', self.anlauf)

    def test_hinweis_auf_ueber_seite_und_zu_tun(self):
        self.assertIn("updateErlaubnisHinweis(u)", self.ueber)
        # update-da und update-anderes-geraet tragen beide eine Version: eine eigene Zeile, nur einmal
        self.assertIn("${zutunErlaubnis(liste)}</ul>", self.start)

    def test_kein_hinweis_ohne_automatik(self):
        """Prüfung Runde 3: Mit „Updates automatisch installieren“ aus installiert die App nichts selbst, also kein Erlaubnis-Hinweis auf der Seite „Über die App“."""
        self.assertIn('u?.art === "link" || u?.auto === false || !updateErlaubnisFehlt()', self.darstellung)

    def test_zu_tun_ohne_automatik_ohne_erlaubnis_zeile(self):
        """Nachbessern Runde 4: Auch die Zeile unter „Zu tun“ nur bei eingeschalteter Automatik; der Server liefert dafür auto an den Update-Einträgen."""
        self.assertIn('liste.some(e => "version" in e && e.auto !== false) || !updateErlaubnisFehlt()', self.start)


class ZuTunUpdateAuto(unittest.TestCase):
    """Nachbessern Runde 4: update-da und update-anderes-geraet tragen auto (Updates automatisch installieren), ab Werk True."""

    def _eintraege(self, **stand):
        """Update-Einträge von zutun._update für einen Stand mit neuerer Version; stand ergänzt bzw. überschreibt Felder."""
        from kern import zutun
        with mock.patch.object(zutun.urheber, "VERSION", "20261201.1742"):
            return zutun._update({"update_neueste": "20991231.2359", "sync_app_neueste": "20991231.2359", **stand})

    def test_ab_werk_an(self):
        self.assertEqual([e["auto"] for e in self._eintraege()], [True, True])

    def test_aus(self):
        self.assertEqual([e["auto"] for e in self._eintraege(update_auto=False)], [False, False])


class FundBrowserFehlt(unittest.TestCase):
    """Fund 8: Links in den Browser stürzen ohne Browser nicht ab."""

    def test_activity_not_found(self):
        haupt = _java("MainActivity.java")
        rumpf = _rumpf(haupt, "    private void imBrowserOeffnen(Uri u) {")
        self.assertIn("catch (ActivityNotFoundException", rumpf)
        self.assertIn("imBrowserOeffnen(u)", haupt)


class FundErinnerungFrist(unittest.TestCase):
    """Fund 10: eine Gesamtfrist ab onReceive, auch wenn der Start der App die Sperre hält."""

    def test_gesamtfrist(self):
        java = _java("Erinnerung.java")
        self.assertIn("static final long GESAMT_FRIST_MS", java)
        rumpf = _rumpf(java, "public void onReceive(Context c, Intent i) {")
        self.assertIn("SystemClock.elapsedRealtime()", rumpf)
        self.assertIn(".join(", rumpf)


class FundWolkeTeil(unittest.TestCase):
    """Fund 11: Neue Dateien erst unter „.teil“, dann umbenennen; vorhandene direkt überschreiben; ohne Umbenennen wie bisher."""

    def test_teil_und_umbenennen(self):
        java = _java("Wolke.java")
        self.assertIn('TEIL = ".teil"', java)
        self.assertIn("DocumentsContract.renameDocument(", java)
        self.assertIn('openOutputStream(', java)

    def test_vorhandene_datei_nie_geloescht(self):
        """Ohne Datei im Ordner hielte ein anderes Gerät dieses für abgemeldet (sync.py zählt nur vorhandene Sync-Dateien als aktiv)."""
        rumpf = _rumpf(_java("Wolke.java"), "private static void hochladen(")
        self.assertNotIn("deleteDocument(r, alt)", rumpf)

    def test_vorhandene_datei_direkt(self):
        """Vorhandene Datei: direkt überschreiben, ohne „.teil“ vorab (Prüfung Runde 1: sonst doppelter Upload ohne Schutz, weil das zweite Schreiben
        dieselbe Lücke hat). Ein Abbruch dort hinterlässt eine kaputte Datei, die der nächste Lauf ersetzt."""
        rumpf = _rumpf(_java("Wolke.java"), "private static void hochladen(")
        self.assertLess(rumpf.index("schreiben(r, quelle, alt)"), rumpf.index("name + TEIL"))


class FundWolkeFremdEntfernt(unittest.TestCase):
    """F4 (12.12.): „Gerät entfernen“ löscht die fremde Sync-Datei im Übergabe-Ordner. Wolke.uebertragen muss das in den Ordner der Person
    übertragen; vorher lud es die Datei sofort wieder herunter und das Gerät tauchte wieder auf. Geändert hat sie das andere Gerät inzwischen
    (anderer Zeitstempel als beim Herunterladen), kommt sie wie bisher herunter."""

    def setUp(self):
        """Liest den Rumpf von Wolke.uebertragen."""
        self.rumpf = _rumpf(_java("Wolke.java"), "static synchronized boolean uebertragen(")

    def test_fremde_lokal_entfernt_wird_im_ordner_geloescht(self):
        bedingung = ('else if (SYNC_DATEI.matcher(name).matches() && !hier.containsKey(name)'
                     ' && e.getValue()[1].equals(merker.getString("ab:" + name, null)))')    # Sicherungen anderer Geräte bleiben unberührt
        self.assertIn(bedingung, self.rumpf)
        zweig = self.rumpf[self.rumpf.index(bedingung) + len(bedingung):]
        self.assertLess(zweig.index("DocumentsContract.deleteDocument(r, quelle)"), zweig.index("else if"))
        self.assertLess(zweig.index('neu.remove("ab:" + name)'), zweig.index("else if"))

    def test_loeschen_vor_herunterladen(self):
        """Der Lösch-Zweig steht vor dem Herunterladen, sonst greift „lokal fehlt“ zuerst."""
        self.assertLess(self.rumpf.index('merker.getString("ab:" + name, null)'), self.rumpf.index('herunterladen(r, quelle, new File(lokal, name))'))


class FundOrdnerFreigabe(unittest.TestCase):
    """Fund 13: Die Freigabe eines früher gewählten Ordners geht zurück."""

    def test_alte_freigabe_zurueck(self):
        ergebnis = _rumpf(_java("MainActivity.java"), "protected void onActivityResult(")
        self.assertIn("releasePersistableUriPermission(", ergebnis)
        self.assertLess(ergebnis.index("releasePersistableUriPermission("), ergebnis.index("putString(ORDNER"))


class UpdateSignaturHuelle(unittest.TestCase):
    """Härtung H2 (Entscheidung des Entwicklers 14.12.2026): Die Hülle prüft vor dem Commit die Ed25519-Signatur über die SHA-256 genau der Bytes,
    die sie in die Session schreibt. Python prüft immer (auch unter API 33), Java ab API 33 zusätzlich mit dem fest einkompilierten Schlüssel."""

    def setUp(self):
        """Liest Update.java ohne Kommentare und roh (die Schlüssel-Konstante steht im Code, nicht im Kommentar)."""
        self.update = _java("Update.java")

    def test_schluessel_wie_python(self):
        treffer = re.search(r'static final String OEFFENTLICH = "([0-9a-f]{64})";', self.update)
        self.assertIsNotNone(treffer, "Konstante OEFFENTLICH fehlt")
        self.assertEqual(treffer.group(1), update.OEFFENTLICH.hex())
        self.assertIn('private static final String X509_KOPF = "302a300506032b6570032100";', self.update)   # RFC 8410: SEQUENCE, OID 1.3.101.112, BIT STRING

    def test_notfall_schluessel_wie_python(self):
        """Zweiter Update-Schlüssel (Sicherheitsbericht 16.12., Punkt 12): Die Hülle kennt denselben Notfall-Schlüssel (leer: keiner) und prüft
        gegen beide; ein leerer Eintrag wird übersprungen."""
        treffer = re.search(r'static final String NOTFALL = "([0-9a-f]{64}|)";', self.update)
        self.assertIsNotNone(treffer, "Konstante NOTFALL fehlt")
        self.assertEqual(treffer.group(1), update.NOTFALL.hex())
        ed = _rumpf(self.update, "private static boolean ed25519(")
        self.assertIn("{OEFFENTLICH, NOTFALL}", ed)
        self.assertIn("isEmpty()", ed)

    def test_gueltig_bis_in_der_nachricht(self):
        """„gültig bis“ aus update.signiert (vierte Angabe) hängt Java genauso an die Nachricht wie update.nachricht."""
        self.assertEqual(update.nachricht("V", "D", "S", "2027-03-01"), b"zeiterfassung-update/1\nV\nD\nS\ngueltig-bis 2027-03-01\n")
        self.assertIn("private static final int ANGABEN = 4;", self.update)
        self.assertIn('static final String GUELTIG_BIS = "gueltig-bis";', self.update)
        rumpf = _rumpf(self.update, "private static boolean signiert(")
        self.assertIn("String bis = teile.get(3).toString();", rumpf)
        self.assertRegex(rumpf, r'nachricht \+= GUELTIG_BIS \+ " " \+ bis \+ "\\n";')

    def test_kein_pruefschluessel_in_der_huelle(self):
        """Der Prüfschlüssel ist ein RFC-Testfall mit öffentlichem privatem Teil: in der Hülle wäre jede Signatur fälschbar."""
        self.assertNotIn(update.PRUEF_OEFFENTLICH.hex(), _alle_java())

    def test_nachricht_wie_python(self):
        self.assertEqual(update.nachricht("V", "D", "S"), b"zeiterfassung-update/1\nV\nD\nS\n")
        self.assertIn('static final String NACHRICHT_KOPF = "zeiterfassung-update/1";', self.update)
        self.assertRegex(self.update, r'NACHRICHT_KOPF \+ "\\n" \+ version \+ "\\n" \+ datei \+ "\\n" \+ sha \+ "\\n";')

    def test_summe_der_uebergebenen_bytes_vor_dem_commit(self):
        rumpf = _rumpf(self.update, "static boolean installieren(")
        self.assertIn("new DigestInputStream(new FileInputStream(datei)", rumpf)
        self.assertLess(rumpf.index("kopieren("), rumpf.index("signiert("))
        self.assertLess(rumpf.index("signiert("), rumpf.index(".commit("))
        self.assertRegex(rumpf, r"if \(!signiert\(hex\(summe\.digest\(\)\)\)\) \{\s*throw new SignatureException")
        self.assertRegex(rumpf, r"catch \(IOException \| GeneralSecurityException \| RuntimeException e\)")
        self.assertIn("abandonSession(nummer)", rumpf.split("catch (")[1])

    def test_python_prueft_immer_java_ab_api_33(self):
        self.assertIn("static final int ED25519_AB = 33;", self.update)
        rumpf = _rumpf(self.update, "private static boolean signiert(")
        self.assertIn('callAttr("update_signatur", sha)', rumpf)
        self.assertRegex(rumpf, r"if \(angaben == null\) \{\s*return false;")
        # Größe vor jeder Abzweigung: Käme None doch als Objekt an, wirft asList und lehnt ab, statt unter API 33 durchzulassen
        self.assertRegex(rumpf, r"if \(teile\.size\(\) != ANGABEN\) \{\s*return false;")
        self.assertLess(rumpf.index("angaben.asList()"), rumpf.index("SDK_INT >= ED25519_AB"))
        self.assertLess(rumpf.index("teile.size()"), rumpf.index("SDK_INT >= ED25519_AB"))
        self.assertIn("bytes(teile.get(2).toString())", rumpf)
        self.assertNotIn("toJava(", rumpf)
        self.assertLess(rumpf.index('"update_signatur"'), rumpf.index("SDK_INT >= ED25519_AB"))
        ed = _rumpf(self.update, "private static boolean ed25519(")
        self.assertIn('KeyFactory.getInstance(ED25519)', ed)
        self.assertIn('java.security.Signature.getInstance(ED25519)', ed)
        self.assertIn('static final String ED25519 = "Ed25519";', self.update)

    def test_ohne_ed25519_im_geraet_nur_python(self):
        """Fehlt Ed25519 im Gerät (Verfahren oder Form des festen Schlüssels), bleibt die Python-Prüfung über dieselbe SHA-256; eine ungültige oder
        kaputte Signatur lehnt ab (kein catch dafür)."""
        rumpf = _rumpf(self.update, "private static boolean signiert(")
        self.assertRegex(rumpf, r"catch \(NoSuchAlgorithmException \| InvalidKeySpecException e\)")
        self.assertNotIn("InvalidKeyException", rumpf)
        self.assertNotIn("SignatureException", rumpf)


class HandyStartSignatur(unittest.TestCase):
    """handy_start.update_signatur: prüft die Signatur des bereiten Pakets über die SHA-256 der Hülle (echtes Ed25519, Prüfschlüssel statt Release-Schlüssel)."""

    VERSION, DATEI = "20261209.0300", "Zeiterfassung-Android.apk"

    def setUp(self):
        """Wegwerf-Datenordner, update_bereit mit Signatur über SHA_OK, Release-Schlüssel durch den Prüfschlüssel ersetzt."""
        try:
            from werkzeuge.bauen import signieren                                     # fehlt in der Weitergabe-Kopie
            from werkzeuge.pruefen import update_spiegel
        except ImportError:
            self.skipTest("nur im Quellprojekt")
        self.ordner = tempfile.TemporaryDirectory()
        self.daten = self.ordner.name
        self.sha = "ab" * 32
        self.sig = signieren.signatur_roh(update_spiegel.PRUEF_PRIVAT, update.nachricht(self.VERSION, self.DATEI, self.sha))
        self._bereit(base64.b64encode(self.sig).decode())
        self.flicken = [mock.patch.object(update, "OEFFENTLICH", update.PRUEF_OEFFENTLICH),
                        mock.patch.dict(handy_start._zustand, {"daten": self.daten}, clear=True)]
        for f in self.flicken:
            f.start()

    def tearDown(self):
        """Flicken zurück, Ordner weg."""
        for f in reversed(self.flicken):
            f.stop()
        self.ordner.cleanup()

    def _bereit(self, sig):
        """Schreibt update_bereit mit der Signatur sig (Base64 oder None)."""
        b = {"version": self.VERSION, "datei": self.DATEI, "sha256": self.sha, "groesse": 1}
        if sig is not None:
            b["sig"] = sig
        sicherung.geraet_aendern(self.daten, update_bereit=b)

    def test_gueltig(self):
        self.assertEqual(handy_start.update_signatur(self.sha), [self.VERSION, self.DATEI, self.sig.hex(), ""])

    def test_andere_bytes_abgelehnt(self):
        self.assertIsNone(handy_start.update_signatur("cd" * 32))

    def test_falsche_signatur_abgelehnt(self):
        self._bereit(base64.b64encode(b"\0" * 64).decode())
        self.assertIsNone(handy_start.update_signatur(self.sha))

    def test_ohne_signatur_abgelehnt(self):
        self._bereit(None)
        self.assertIsNone(handy_start.update_signatur(self.sha))

    def test_release_schluessel_lehnt_pruefsignatur_ab(self):
        with mock.patch.object(update, "OEFFENTLICH", bytes.fromhex("39bb2e3acaaa85cbfcf63086b0d285479af4cd8cefd0b0b0f84c48adf694be39")):
            self.assertIsNone(handy_start.update_signatur(self.sha))

    def test_ungueltige_summe_abgelehnt(self):
        for sha in ("", "AB" * 32, "ab" * 31, None, 5):
            self.assertIsNone(handy_start.update_signatur(sha), sha)

    def test_vor_dem_start_none(self):
        handy_start._zustand.clear()
        self.assertIsNone(handy_start.update_signatur(self.sha))


if __name__ == "__main__":
    unittest.main()
