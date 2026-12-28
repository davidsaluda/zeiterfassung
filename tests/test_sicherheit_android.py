# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Android-Kurzbefehle am App-Symbol (Phase 2, funktionen 12): nur drei feste Werte, nie Text aus dem Intent in JavaScript."""
import os
import re
import unittest

HAUPT = os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main")
KURZBEFEHLE = ("kommen_ho", "kommen_dst", "gehen", "pause", "weiter")
AKTION = "de.zeiterfassung.app.KURZBEFEHL"


def _lesen(*teile):
    """Liest eine Datei unterhalb von mobil/android/app/src/main (bzw. den angegebenen Pfad) als Text."""
    with open(os.path.join(*teile), encoding="utf-8") as f:
        return f.read()


def _ohne_kommentare(java):
    """Entfernt Block- und Zeilenkommentare, damit keine Prüfung an einem auskommentierten Rest hängt.
    Nur mit Leerraum oder Zeilenanfang davor, sonst fielen "http://…" und setType("*/*") samt Code dahinter weg."""
    ohne_block = re.sub(r"(?:^|(?<=\s))/\*.*?\*/", "", java, flags=re.S | re.M)
    return re.sub(r"(?:^|(?<=\s))//[^\n]*", "", ohne_block, flags=re.M)


def _rumpf(java, kopf):
    """Liefert den Rumpf der Methode, die mit kopf beginnt (bis zur schließenden Klammer auf Einrückung 4)."""
    return java.split(kopf)[1].split("\n    }")[0]


def _block(text, kopf):
    """Liefert den Inhalt des Blocks, der mit kopf (endet auf „{“) beginnt, bis zur passenden schließenden Klammer (zählt Klammern)."""
    anfang = text.index(kopf) + len(kopf)
    tiefe = 1
    for stelle in range(anfang, len(text)):
        tiefe += {"{": 1, "}": -1}.get(text[stelle], 0)
        if tiefe == 0:
            return text[anfang:stelle]
    raise ValueError(f"Block {kopf!r} ohne Ende")


class AndroidKurzbefehle(unittest.TestCase):
    """Die Activity ist exportiert: Jede App kann sie mit beliebigen Extras starten. Deshalb gehen nur Konstanten aus der festen Liste an die Oberfläche."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))

    def test_drei_feste_kurzbefehle(self):
        xml = _lesen(HAUPT, "res", "xml", "shortcuts.xml")
        self.assertEqual(re.findall(r'android:shortcutId="([^"]+)"', xml), list(KURZBEFEHLE))
        self.assertEqual(xml.count(f'android:action="{AKTION}"'), len(KURZBEFEHLE))
        self.assertEqual(xml.count('android:targetClass="de.zeiterfassung.app.Kurzbefehl"'), len(KURZBEFEHLE))   # nicht exportierter Alias (Fund 1, 08.12.2026)
        self.assertEqual(xml.count('android:targetPackage="de.zeiterfassung.app"'), len(KURZBEFEHLE))
        self.assertEqual(re.findall(r'<extra android:name="kurzbefehl" android:value="([^"]+)"', xml), list(KURZBEFEHLE))
        self.assertNotRegex(xml, r'Label="[^@]')                               # Texte nur aus strings.xml
        texte = _lesen(HAUPT, "res", "values", "strings.xml")
        for name, text in (("kurzbefehl_kommen_ho", "Kommen Homeoffice"), ("kurzbefehl_kommen_ho_kurz", "Homeoffice"),
                           ("kurzbefehl_kommen_dst", "Kommen Büro"), ("kurzbefehl_kommen_dst_kurz", "Büro"),
                           ("kurzbefehl_gehen", "Gehen"), ("kurzbefehl_gehen_kurz", "Gehen"),
                           ("kurzbefehl_pause", "Pause"), ("kurzbefehl_weiter", "Weiter")):
            self.assertIn(f'<string name="{name}">{text}</string>', texte)

    def test_manifest_meta_data(self):
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        activity = manifest.split('android:name=".MainActivity"')[1].split("</activity>")[0]
        self.assertIn('<meta-data android:name="android.app.shortcuts" android:resource="@xml/shortcuts" />', activity)

    def test_keine_neue_bibliothek(self):
        """Wächter: ZXing bleibt die einzige Java-Bibliothek, kein androidx."""
        gradle = _lesen(HAUPT, "..", "..", "build.gradle")
        abhaengig = gradle.split("dependencies {")[1].split("}")[0]
        self.assertEqual(re.findall(r'implementation "([^"]+)"', abhaengig), ["com.google.zxing:core:3.6.0"])
        self.assertNotIn("androidx", gradle)

    def test_extra_nur_aus_fester_liste(self):
        self.assertIn(f'static final String KURZBEFEHL = "{AKTION}"', self.java)
        self.assertIn('KURZBEFEHLE = {"kommen_ho", "kommen_dst", "gehen", "pause", "weiter"}', self.java)
        self.assertIn("for (String fest : KURZBEFEHLE)", self.java)
        # Hauptregel: kurzbefehlOffen bekommt nur die Konstante aus der Liste oder null, nie den Wert aus dem Intent
        zuweisungen = {rechts.strip() for rechts in re.findall(r"kurzbefehlOffen\s*=(?!=)([^;]+);", self.java)}
        self.assertEqual(zuweisungen, {"fest", "null", "festerKurzbefehl(zustand.getString(KURZBEFEHL_OFFEN))"})   # Neuaufbau: auch der gesicherte Wert geht durch die Liste
        merken = _rumpf(self.java, "private void kurzbefehlMerken(Intent i) {")
        self.assertEqual(len(re.findall(r"\bwert\b", merken)), 3)               # Deklaration, getStringExtra, fest.equals(wert)
        self.assertIn("!KURZBEFEHL.equals(i.getAction())", merken)              # nur die eigene Action
        for zeile in self.java.splitlines():
            if "evaluateJavascript(" in zeile or "loadUrl(" in zeile:
                for verboten in ("getStringExtra", "getIntent", "getExtras", "wert"):
                    self.assertNotIn(verboten, zeile)
        self.assertIn('typeof kurzbefehl === \\"function\\"', self.java)       # Oberfläche ohne kurzbefehl(): nichts passiert
        self.assertNotIn("#/stempel", self.java)                                 # keine Adresse stempelt

    def test_genau_einmal_je_intent(self):
        """Neuaufbau (Drehen, Rückkehr nach Prozess-Ende) und Start aus den Letzten Apps stempeln nicht erneut."""
        self.assertIn("if (zustand == null) {", self.java)
        self.assertIn("(i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0", self.java)
        self.assertIn("kurzbefehlOffen = null;", self.java)
        self.assertRegex(self.java, r"catch \(RuntimeException \w+\)")          # kaputtes Paket einer fremden App

    def test_on_new_intent(self):
        self.assertIn("protected void onNewIntent(Intent i) {", self.java)
        neu = _rumpf(self.java, "protected void onNewIntent(Intent i) {")
        self.assertIn("setIntent(i);", neu)
        self.assertIn("kurzbefehlMerken(i);", neu)
        self.assertIn("kurzbefehlAusfuehren();", neu)                           # läuft die Seite schon, gleich ausführen
        self.assertIn("kurzbefehlMerken(getIntent());", _rumpf(self.java, "protected void onCreate("))

    def test_uebergabe_erst_nach_dem_laden(self):
        self.assertIn("public void onPageFinished(WebView v, String adresse) {", self.java)
        self.assertIn("!eigeneAdresse.isEmpty() && adresse.startsWith(eigeneAdresse)", self.java)
        self.assertIn("if (kurzbefehlOffen == null || !seiteGeladen)", _rumpf(self.java, "private void kurzbefehlAusfuehren() {"))


    def test_oberflaeche_kennt_dieselben_kennungen(self):
        """Die Oberfläche (app/web/stempeluhr.js) nimmt genau die drei Kennungen an, die die Hülle weitergibt, sonst liefe ein Kurzbefehl ins Leere."""
        js = _lesen(HAUPT, "..", "..", "..", "..", "..", "app", "web", "stempeluhr.js")
        self.assertIn("async function kurzbefehl(kennung) {", js)
        orte = re.search(r"const KURZBEFEHL_ORT = new Map\(\[(.*)\]\);", js)[1]
        aktionen = re.findall(r'"(\w+)"', re.search(r"const KURZBEFEHL_AKTIONEN = \[(.*)\];", js)[1])
        self.assertEqual(sorted([*re.findall(r'\["(\w+)", "\w+"\]', orte), *aktionen]), sorted(KURZBEFEHLE))
        for aktion in aktionen:
            self.assertIn(f'kennung === "{aktion}"', js)

class AndroidFundeSicherheitspruefung(unittest.TestCase):
    """Funde der Sicherheitsprüfung vom 19.11.2026 in der Android-Hülle (Gerätesicherung, Ordnerwahl nach Neuaufbau, Extras fremder Apps)."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare und den Rumpf von onCreate."""
        self.java = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))
        self.oncreate = _rumpf(self.java, "protected void onCreate(")

    def test_sicherung_android_9_bis_11_nur_verschluesselt(self):
        """Android 9 bis 11 lesen backup_rules.xml: in die Google-Sicherung nur Ende-zu-Ende verschlüsselt, der Umzug per Kabel oder WLAN bleibt (wie data_extraction_rules.xml ab Android 12)."""
        xml = re.sub(r"<!--.*?-->", "", _lesen(HAUPT, "res", "xml", "backup_rules.xml"), flags=re.S)
        includes = re.findall(r"<include\b[^>]*>", xml)
        self.assertEqual(sorted(re.findall(r'requireFlags="([^"]*)"', " ".join(includes))), ["clientSideEncryption", "deviceToDeviceTransfer"])
        for include in includes:
            self.assertIn('domain="file" path="daten/zeiterfassung.db"', include)
            self.assertIn("requireFlags=", include)                               # kein include ohne Bedingung
        regeln = _lesen(HAUPT, "res", "xml", "data_extraction_rules.xml")
        self.assertIn('<cloud-backup disableIfNoEncryptionCapabilities="true">', regeln)
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.assertIn('android:fullBackupContent="@xml/backup_rules"', manifest)
        self.assertIn('android:dataExtractionRules="@xml/data_extraction_rules"', manifest)

    def test_bruecke_prueft_in_jeder_methode_die_eigene_seite(self):
        """Sicherheit Nr. 17: Jede Methode der JavaScript-Brücke prüft zuerst eigeneSeite(), und die vergleicht die geladene Seite des WebView
        mit der eigenen Adresse (nicht nur, ob der Dienst läuft); fremder Inhalt im WebView erreicht die Brücke so nicht."""
        bruecke = self.java.split('}, "ZeiterfassungHuelle")')[0].split("addJavascriptInterface(")[1]
        methoden = bruecke.split("@android.webkit.JavascriptInterface")[1:]
        self.assertGreaterEqual(len(methoden), 9)
        for methode in methoden:
            kopf, rumpf = methode.split("{", 1)
            self.assertIn("eigeneSeite()", rumpf.split(";")[0], kopf.strip())
        pruefung = _rumpf(self.java, "private boolean eigeneSeite(")
        self.assertIn("geladeneAdresse.startsWith(eigeneAdresse)", pruefung)
        self.assertIn("geladeneAdresse = adresse", _rumpf(self.java, "public void onPageStarted(").replace("    ", ""))

    def test_thema_der_seite_nur_als_fester_wert(self):
        """Brücke themaMelden: nur „hell“ oder „dunkel“ wirken, jeder andere Text der Seite wird übergangen und nie weitergereicht."""
        rumpf = _rumpf(self.java, "public void themaMelden(String thema)")
        self.assertIn('"dunkel".equals(thema)', rumpf)
        self.assertIn('"hell".equals(thema)', rumpf)
        self.assertNotIn("thema)", rumpf.split("runOnUiThread")[1])          # in die Hülle geht nur ein boolean, nie der Text

    def test_android_7_und_8_ohne_sicherung(self):
        """Sicherheit Nr. 19: Android 7 und 8 kennen requireFlags nicht und sicherten die Datenbank sonst unverschlüsselt ins Google-Konto.
        allowBackup kommt deshalb aus einer Ressource: bis API 27 false, ab API 28 (values-v28) true mit den Regeln samt requireFlags."""
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.assertIn('android:allowBackup="@bool/sicherung_erlaubt"', manifest)
        self.assertNotIn('android:allowBackup="true"', manifest)
        self.assertRegex(_lesen(HAUPT, "res", "values", "sicherung.xml"), r'<bool name="sicherung_erlaubt">false</bool>')
        self.assertRegex(_lesen(HAUPT, "res", "values-v28", "sicherung.xml"), r'<bool name="sicherung_erlaubt">true</bool>')

    def test_ordnerwahl_nach_neuaufbau_ohne_absturz(self):
        """Nach einem Neuaufbau der Activity kommt die Antwort der Ordnerwahl, bevor der Start-Faden Python geladen hat: start ist dann noch null."""
        zweig = self.java.split("anfrage == ORDNER_WAEHLEN")[1].split("\n        }")[0]
        self.assertIn("if (start != null)", zweig)
        self.assertIn("private volatile PyObject start;", self.java)

    def test_start_faden_uebernimmt_den_ordner_nach_dem_start(self):
        """starten() übergeht den Ordner, wenn der Dienst schon läuft; deshalb liest der Faden die Wahl erst nach dem Start (und nach start = …) noch einmal."""
        start = self.oncreate.index('callAttr("starten"')
        zuweisung = self.oncreate.index("start = modul;")
        self.assertLess(start, zuweisung)
        nachher = self.oncreate[zuweisung:]
        self.assertIn("getString(ORDNER", nachher)
        self.assertIn('callAttr("ziel_setzen"', nachher)
        self.assertNotIn("equals(ordner)", nachher)                                # Python hielte sonst den alten Ordner, wenn ordner schon die neue Wahl war
        self.assertNotIn('start = Python.getInstance()', self.oncreate)            # start erst setzen, wenn der Dienst läuft

    def test_startzeit_nur_im_debug_bau(self):
        """Die Messzeile zur Startzeit steht nur in Debug-Bauten im Log (BuildConfig.DEBUG, dafür buildConfig true im Bauskript), nicht in der Release-App."""
        messung = _block(self.oncreate, "if (BuildConfig.DEBUG) {")
        self.assertIn('Log.i(TAG, "Start: Oberfläche "', messung)
        self.assertEqual(self.java.count('"Start: Oberfläche "'), 1)
        self.assertRegex(_lesen(HAUPT, "..", "..", "build.gradle"), r"buildFeatures\s*\{\s*buildConfig = true\s*\}")

    def test_selbsttest_extra_gegen_kaputtes_paket(self):
        """Die Activity ist exportiert: Ein kaputtes Paket einer fremden App darf den Start nicht abbrechen."""
        self.assertNotIn("getBooleanExtra(", self.oncreate)
        hilfe = _rumpf(self.java, "private static boolean selbsttestGewuenscht(Intent i) {")
        self.assertIn('i.getBooleanExtra("selbsttest", false)', hilfe)
        self.assertRegex(hilfe, r"catch \(RuntimeException \w+\)")
        self.assertEqual(self.java.count("getBooleanExtra("), 1)

    def test_selbsttest_nur_ohne_laufenden_dienst(self):
        """Der Selbsttest setzt die Regeln im Speicher kurz auf die eingebauten zurück; läuft der Dienst schon, könnte er sie in die echte Datenbank schreiben."""
        self.assertIn('if (selbsttest && modul.callAttr("zugang").toString().isEmpty())', self.oncreate)
        self.assertLess(self.oncreate.index('callAttr("selbsttest")'), self.oncreate.index('callAttr("starten"'))

    def test_selbsttest_und_start_unter_einer_sperre(self):
        """Zwei Activitys im selben Prozess (MULTIPLE_TASK, Neuaufbau während des Selbsttests): Startet die zweite den Dienst, während die erste
        den Selbsttest rechnet, setzt dessen Aufräumen die geladenen eigenen Regeln auf die eingebauten zurück. Prüfung, Selbsttest und Start
        laufen deshalb unter einer Sperre für den ganzen Prozess (static), nicht je Activity."""
        self.assertIn("static final Object START_SPERRE = new Object();", self.java)     # ohne private: auch der Sync vor der Erinnerung (Erinnerung.java) nimmt sie
        block = _block(self.oncreate, "synchronized (START_SPERRE) {")
        for aufruf in ('callAttr("zugang")', 'callAttr("selbsttest")', 'callAttr("starten"'):
            self.assertIn(aufruf, block)

    def test_uebersprungener_selbsttest_meldet_sich(self):
        """Wer per adb prüft, sieht im Log, dass der Selbsttest übersprungen wurde; ein normaler Start ohne Extra meldet nichts."""
        zweig = self.oncreate.split("} else if (selbsttest) {")[1].split("}")[0]
        self.assertIn('Log.i(TAG, "Selbsttest übersprungen: App läuft schon");', zweig)


class AndroidStartTempo(unittest.TestCase):
    """Phase 3 „Tempo“: Der Start packt die Oberfläche nur nach einer Installation aus, startet Python im Start-Faden und zeigt sofort eine Ladeseite."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare und die Rümpfe von onCreate und oberflaecheBereitstellen."""
        self.java = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))
        self.oncreate = _rumpf(self.java, "protected void onCreate(")
        self.bereitstellen = _rumpf(self.java, "private void oberflaecheBereitstellen(File web_ordner) throws IOException {")

    def test_auspacken_nur_bei_neuer_installation(self):
        """Merker aus Version und Installationszeit (auch gleiche Version neu installiert packt aus); er liegt außerhalb von web/ und daten/.
        Reihenfolge: Merker löschen, leeren, auspacken, Merker schreiben; ein abgebrochenes Auspacken wiederholt sich so beim nächsten Start."""
        b = self.bereitstellen
        self.assertIn("lastUpdateTime", b)
        self.assertIn("versionName", b)
        self.assertIn('new File(getNoBackupFilesDir(), "web.stand")', b)
        self.assertIn('new File(web_ordner, "index.html").isFile()', b)
        reihenfolge = [b.index(t) for t in ("merker.delete()", "leeren(web_ordner);", "auspacken(getAssets()", "new FileOutputStream(merker)")]
        self.assertEqual(reihenfolge, sorted(reihenfolge))
        self.assertNotIn("leeren(", self.oncreate)

    def test_auspacken_unter_der_start_sperre(self):
        """Eine zweite Activity darf nicht leeren, während die erste auspackt oder der Dienst schon ausliefert."""
        block = _block(self.oncreate, "synchronized (START_SPERRE) {")
        self.assertIn("oberflaecheBereitstellen(web_ordner);", block)

    def test_python_startet_im_start_faden(self):
        """PyApplication startete Python im Hauptfaden vor dem ersten Bild; jetzt startet es der Start-Faden einmal je Prozess unter der Sperre."""
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.assertNotIn("PyApplication", manifest)
        block = _block(self.oncreate, "synchronized (START_SPERRE) {")
        self.assertIn("if (!Python.isStarted()) {", block)
        self.assertIn("Python.start(new AndroidPlatform(app));", block)
        self.assertLess(block.index("Python.start("), block.index("Python.getInstance()"))

    def test_ladeseite_sofort_und_ohne_fremde_daten(self):
        """Bis der Dienst bereit ist, zeigt der WebView eine feste Ladeseite (nur der Text aus strings.xml, ohne Basisadresse);
        die Zurück-Taste führt danach nicht auf sie zurück."""
        zeile = next(z for z in self.oncreate.splitlines() if "loadDataWithBaseURL(" in z)
        self.assertIn("loadDataWithBaseURL(null, ", zeile)
        self.assertIn("LADESEITE", zeile)
        self.assertIn("getString(R.string.startet)", self.oncreate)
        self.assertLess(self.oncreate.index("loadDataWithBaseURL("), self.oncreate.index("new Thread("))
        self.assertIn("startsWith(eigeneAdresse)", _rumpf(self.java, "private boolean kannZurueck() {"))

    def test_zurueck_bei_offenem_menue_vor_ende_des_ladens(self):
        """Fund 17.12.2026 (Emulator): Zurück bei offenem Menü schloss einmal die App. Das Menü (ein Blatt) legt per pushState einen Eintrag an;
        öffnete es vor onPageFinished, strich clearHistory dort den Eintrag der Seite darunter. canGoBack war danach falsch, die Geste gehörte
        Android, und weil blatt() den Eintrag eines per X geschlossenen Blatts wiederverwendet, blieb das bis zum nächsten Seitenwechsel so.
        Die Ladeseite fällt jetzt schon beim ersten Eintrag der eigenen Seite aus dem Verlauf (doUpdateVisitedHistory, bevor ein Skript der Seite
        pushState aufrufen kann), nicht mehr nach dem Laden. Sie muss weg sein, sonst führte das history.back() in blattVerlauf (Menü per X
        geschlossen, dann Zurück) auf sie. kannZurueck() sichert die Taste zusätzlich: zurück nur, wenn davor eine eigene Seite liegt."""
        self.assertNotIn("clearHistory", _block(self.java, "public void onPageFinished(WebView v, String adresse) {"))
        eintrag = _block(self.java, "public void doUpdateVisitedHistory(WebView v, String adresse, boolean neuLaden) {")
        self.assertIn("v.clearHistory();", eintrag)
        self.assertIn("adresse.startsWith(eigeneAdresse)", eintrag)
        self.assertLess(eintrag.index("v.clearHistory();"), eintrag.index("zurueckAktualisieren();"))
        self.assertEqual(self.java.count("clearHistory"), 1)
        rumpf = _rumpf(self.java, "private boolean kannZurueck() {")
        self.assertIn("copyBackForwardList()", rumpf)
        self.assertIn("getCurrentIndex() - 1", rumpf)
        self.assertNotIn("canGoBack", self.java)          # eine Entscheidung für Zurück-Taste (bis 12) und Geste (ab 13)
        self.assertIn("kannZurueck()", _rumpf(self.java, "public void onBackPressed() {"))
        self.assertIn("kannZurueck()", _rumpf(self.java, "private void zurueckAktualisieren() {"))

    def test_vor_der_eigenen_seite_keine_navigation_und_kein_download(self):
        """Nachprüfung 22.11.2026: Solange eigeneAdresse leer ist (Ladeseite), war startsWith("") immer wahr: Jede Navigation und jeder Download
        wäre durchgegangen. Jetzt lehnt die erste Anweisung beides ab."""
        navigation = _block(self.java, "public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest anfrage) {").strip()
        self.assertTrue(navigation.startswith("if (eigeneAdresse.isEmpty()) {\n                    return true;"), navigation[:80])
        download = _block(self.java, "web.setDownloadListener((adresse, agent, inhaltsangabe, typ, laenge) -> {").strip()
        self.assertTrue(download.startswith("if (eigeneAdresse.isEmpty() || !adresse.startsWith(eigeneAdresse)) {"), download[:80])


class AndroidGroesse(unittest.TestCase):
    """Phase 3 „Apps verkleinern“ (A1 bis A3): was das APK weglässt oder anders packt. Belegt am gebauten APK im Emulator, hier der Wächter auf den Bau."""

    def setUp(self):
        """Liest build.gradle der App ohne Kommentare."""
        self.gradle = _ohne_kommentare(_lesen(HAUPT, "..", "..", "build.gradle"))

    def test_a1_native_bibliotheken_gepackt(self):
        """A1: Die .so liegen gepackt im APK (rund 9,6 MB kleiner beim Herunterladen); Android packt sie bei der Installation aus."""
        self.assertIn("useLegacyPackaging = true", _block(_block(self.gradle, "packaging {"), "jniLibs {"))

    def test_a2_oberflaeche_nicht_doppelt_im_python_teil(self):
        """A2: app/web kommt nur einmal ins APK (assets/web); im Python-Teil (app.imy) fehlt es, desktop.py bleibt (server.py braucht es)."""
        quelle = _block(self.gradle, "sourceSets {")
        self.assertIn('srcDir "../../../app"', quelle)
        self.assertIn('exclude "web/**"', quelle)
        self.assertNotIn("desktop", quelle)

    def test_a3_keine_startbilder_fuer_ios(self):
        """A3: Die Startbilder (start-*.png) sind nur für das iPhone; die Android-Hülle lässt sie weg."""
        self.assertIn('exclude "start-*.png"', _block(self.gradle, 'tasks.register("oberflaecheKopieren", Sync) {'))

    def test_alte_dateien_der_oberflaeche_fallen_aus_dem_paket(self):
        """Release 22.11.2026: Eine Copy-Aufgabe ließ gelöschte Dateien (app.js, hilfe_leicht.js) in build/oberflaeche liegen, sie kamen ins APK.
        Sync entfernt im Ziel alles, was in app/web nicht mehr steht."""
        self.assertIn('tasks.register("oberflaecheKopieren", Sync) {', self.gradle)
        self.assertNotIn('tasks.register("oberflaecheKopieren", Copy)', self.gradle)

    def test_startbilder_nur_als_ios_startbild_verlinkt(self):
        """Wächter für A3: Nur index.html nennt start-*.png, und nur als apple-touch-startup-image. Lädt die Oberfläche sie anders, fehlten sie auf Android."""
        web = os.path.join(os.path.dirname(__file__), "..", "app", "web")
        startbild = re.compile(r"start-\d+x\d+")
        for ordner, _, namen in os.walk(web):                  # auch Unterordner (seiten/, bausteine/ nach dem Schnitt)
            for name in namen:
                if name.endswith((".js", ".css", ".webmanifest")):
                    self.assertIsNone(startbild.search(_lesen(ordner, name)), name)
        for zeile in _lesen(web, "index.html").splitlines():
            if startbild.search(zeile):
                self.assertIn('rel="apple-touch-startup-image"', zeile)



class AndroidWolkeGroessengrenze(unittest.TestCase):
    """Sicherheitsfund S2 (14.12.2026): Dateien aus dem Cloud-Ordner kommen nur bis zur Grenze der Sync-Dateien in den App-Speicher."""

    def setUp(self):
        """Liest Wolke.java und MainActivity.java ohne Kommentare."""
        pfad = (HAUPT, "java", "de", "zeiterfassung", "app")
        self.wolke = _ohne_kommentare(_lesen(*pfad, "Wolke.java"))
        self.haupt = _ohne_kommentare(_lesen(*pfad, "MainActivity.java"))

    def test_grenze_gleich_der_python_grenze(self):
        """Wolke.MAX_DATEI hat denselben Wert wie sicherung.MAX_DATEI (Produkt der Faktoren im Quelltext)."""
        from daten import sicherung
        treffer = re.search(r"static final long MAX_DATEI = ([0-9L *]+);", self.wolke)
        self.assertIsNotNone(treffer, "Wolke.MAX_DATEI fehlt")
        wert = 1
        for faktor in re.findall(r"\d+", treffer.group(1)):
            wert *= int(faktor)
        self.assertEqual(wert, sicherung.MAX_DATEI)

    def test_kopieren_mit_grenze_bricht_ab(self):
        """MainActivity.kopieren mit Grenze wirft beim Überschreiten, statt weiter zu schreiben."""
        rumpf = _block(self.haupt, "static void kopieren(InputStream ein, OutputStream aus, long grenze) throws IOException {")
        self.assertIn("> grenze", rumpf)
        self.assertIn("throw new IOException(", rumpf)

    def test_herunterladen_mit_grenze_und_ohne_rest(self):
        """Das Herunterladen fremder Dateien nutzt die Grenze und löscht die Teil-Datei bei einem Fehler."""
        rumpf = _block(self.wolke, "private static void herunterladen(ContentResolver r, Uri quelle, File ziel) throws IOException {")
        self.assertIn("MainActivity.kopieren(ein, aus, MAX_DATEI)", rumpf)
        self.assertIn("teil.delete()", rumpf)
        self.assertIn("herunterladen(r, quelle, new File(lokal, name));", _rumpf(self.wolke, "static synchronized boolean uebertragen("))


if __name__ == "__main__":
    unittest.main()
