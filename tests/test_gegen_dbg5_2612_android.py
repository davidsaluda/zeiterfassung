# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 5 (26.12.2026) zur Android-Hülle: ältere Android-Versionen, Zeit und Gebietsschema, Systemeinstellungen, Cloud-Ordner.

Nur Text der Java-Dateien (kein Gerät): Was auf API 24 bis 33 mit einer Ausnahme (NoSuchMethodError, NoClassDefFoundError, SecurityException) endet,
ist hier an festen Mustern nachweisbar. Reine Quelltext-Wächter: Sie belegen das Verhalten nicht am Gerät (das steht in OPTIMIERUNG.md, Durchgang 5, Emulator-Läufe).
"""
import glob
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA_ORDNER = os.path.join(HAUPT, "java", "de", "zeiterfassung", "app")
MIN_SDK = 24
# Bibliotheks-Aufrufe, die es auf Android erst nach API 24 gibt (ohne Desugaring NoSuchMethodError); Zahl = erste Stufe mit dem Aufruf.
ZU_NEU = {
    r"\bList\.of\(": 30, r"\bSet\.of\(": 30, r"\bMap\.of\(": 30, r"\bMap\.entry\(": 30, r"\.isBlank\(\)": 33, r"\.strip\(\)": 33,
    r"\.readAllBytes\(": 33, r"\.transferTo\(": 33, r"\bPath\.of\(": 33, r"\bPaths\.get\(": 26, r"java\.nio\.file": 26, r"java\.time\.": 26,
    r"requireNonNullElse": 30, r"\.toList\(\)": 34, r"\.getFirst\(\)": 35, r"\.getLast\(\)": 35, r"\.repeat\(": 33, r"\.getMainExecutor\(": 28,
    r"\.getLongVersionCode\(": 28, r"\.setDecorFitsSystemWindows\(": 30, r"\.setForceDark\(": 29, r"setAlgorithmicDarkeningAllowed": 33,
    r"\.registerReceiver\([^)]*,[^)]*,[^)]*\)": 33, r"\bHexFormat\b": 34,  # Java 17, auf Android erst ab API 34
}


def _alle_java():
    """Liefert {Dateiname: Text ohne Kommentare} aller Java-Dateien der Hülle."""
    return {os.path.basename(p): _ohne_kommentare(_lesen(p)) for p in glob.glob(os.path.join(JAVA_ORDNER, "*.java"))}


class AelterAndroid(unittest.TestCase):
    """Aufrufe, die auf API 24 bis 33 fehlen, dürfen nirgends ungeschützt stehen."""

    def setUp(self):
        """Liest alle Java-Dateien ohne Kommentare."""
        self.java = _alle_java()

    def test_mindeststufe_bleibt_24(self):
        """Der Gegentest rechnet mit minSdk 24; ändert sich das, muss die Liste ZU_NEU neu gedacht werden."""
        gradle = _lesen(HAUPT, "..", "..", "build.gradle")
        self.assertRegex(gradle, r"minSdk\s+%d\b" % MIN_SDK)

    def test_keine_zu_neuen_bibliotheksaufrufe(self):
        """Keine Java-9-bis-21-Bequemmethode und kein java.time in der Hülle (fehlt auf älteren Android-Versionen)."""
        funde = [(name, muster) for name, text in self.java.items() for muster in ZU_NEU if re.search(muster, text)]
        self.assertEqual(funde, [])

    def test_kanal_nur_ab_android_8(self):
        """NotificationChannel gibt es erst ab API 26: jeder Aufruf von kanal() steht hinter der Prüfung SDK_INT >= 26."""
        for name in ("Erinnerung.java", "Uhrmeldung.java"):
            text = self.java[name]
            aufrufe = re.findall(r"([^\n]*)\bkanal\(c, m\)", text)
            self.assertTrue(aufrufe, name)
            for zeile in aufrufe:
                self.assertRegex(zeile, r"SDK_INT\s*>=\s*26", name)

    def test_webview_paket_nur_ab_android_8(self):
        """WebView.getCurrentWebViewPackage gibt es ab API 26; auf 24 und 25 wird die Kennung des WebViews gelesen."""
        text = self.java["MainActivity.java"]
        aufrufe = re.findall(r"([^\n]*)getCurrentWebViewPackage\(\)", text)
        self.assertEqual(len(aufrufe), 2)
        for zeile in aufrufe:
            self.assertRegex(zeile, r"SDK_INT\s*>=\s*26\s*\?")

    def test_genauer_alarm_nur_mit_pruefung_ab_android_12(self):
        """canScheduleExactAlarms gibt es ab API 31: jeder Aufruf steht rechts von SDK_INT < 31 || (Planen) oder SDK_INT >= 31 && (Hinweis), sonst NoSuchMethodError auf 24 bis 30."""
        text = self.java["Erinnerung.java"]
        self.assertEqual(len(re.findall(r"canScheduleExactAlarms", text)), 2)
        self.assertEqual(len(re.findall(r"SDK_INT\s*(?:<\s*31\s*\|\||>=\s*31\s*&&)\s*!?\s*\w+(?:\.getSystemService\(AlarmManager\.class\))?\.canScheduleExactAlarms\(\)", text)), 2)

    def test_zurueck_geste_nur_ab_android_13(self):
        """OnBackInvokedDispatcher (API 33) wird erst nach der Stufenprüfung berührt."""
        rumpf = _rumpf(self.java["MainActivity.java"], "private void zurueckAktualisieren()")
        vor = rumpf.split("getOnBackInvokedDispatcher")[0]
        self.assertRegex(vor, r"SDK_INT\s*<\s*33")

    def test_benachrichtigungsrecht_nur_ab_android_13(self):
        """POST_NOTIFICATIONS gibt es ab API 33: vor der Anfrage steht SDK_INT < 33 als Abkürzung."""
        text = self.java["MainActivity.java"]
        self.assertRegex(text, r"SDK_INT\s*<\s*33\s*\|\|[^\n]*POST_NOTIFICATIONS")

    def test_insets_controller_nur_ab_android_11(self):
        """getInsetsController (API 30) steht nur in Methoden mit Stufenprüfung >= 30."""
        text = self.java["MainActivity.java"]
        for stelle in re.finditer(r"getInsetsController\(\)", text):
            davor = text[max(0, stelle.start() - 700):stelle.start()]
            stufen = re.findall(r"SDK_INT\s*(?:<|>=)\s*(\d+)", davor)
            self.assertTrue(stufen and int(stufen[-1]) >= 30, text[stelle.start() - 80:stelle.start()])

    def test_ed25519_nur_ab_der_stufe_mit_provider(self):
        """Die Ed25519-Prüfung über java.security hängt an einer Stufe (ED25519_AB); darunter greift der eingebaute Weg."""
        text = self.java["Update.java"]
        self.assertRegex(text, r"SDK_INT\s*>=\s*ED25519_AB")


class ZeitUndGebietsschema(unittest.TestCase):
    """Uhrzeit, Dauer und Zahlen hängen weder von Sprache, 12-Stunden-Anzeige noch von der Zeitumstellung ab."""

    def setUp(self):
        """Liest alle Java-Dateien ohne Kommentare."""
        self.java = _alle_java()

    def test_jedes_datumsformat_mit_festem_gebietsschema(self):
        """new SimpleDateFormat(...) ohne Locale läse bei Arabisch andere Ziffern und bei Englisch AM/PM aus der Systemeinstellung."""
        for name, text in self.java.items():
            for aufruf in re.findall(r"new SimpleDateFormat\(([^;]*?)\)\s*[.;)]", text):
                self.assertIn("Locale.", aufruf, name)

    def test_formate_mit_24_stunden_und_ohne_woche_jahr(self):
        """HH (24 Stunden), nie hh oder a (12 Stunden); yyyy statt YYYY (Wochenjahr, falsch um den Jahreswechsel)."""
        for name, text in self.java.items():
            for muster in re.findall(r"\"([yMdHhmsa.,: ]{4,})\"", text):
                self.assertNotRegex(muster, r"hh|a|YYYY", (name, muster))

    def test_keine_zahlenformatierung_ohne_gebietsschema(self):
        """String.format mit %d oder %s ohne Locale schreibt auf Arabisch Ziffern des Systems; erlaubt ist nur Hex (%02x)."""
        for name, text in self.java.items():
            for aufruf in re.findall(r"String\.format\(\"([^\"]*)\"", text):
                self.assertEqual(aufruf, "%02x", name)

    def test_keine_gross_klein_umwandlung_ohne_gebietsschema(self):
        """toLowerCase()/toUpperCase() ohne Locale macht im türkischen Gebietsschema aus I ein ı und bricht feste Vergleiche."""
        for name, text in self.java.items():
            self.assertNotRegex(text, r"\.to(Lower|Upper)Case\(\)", name)

    def test_keine_systemformate_fuer_die_uhr(self):
        """DateFormat.is24HourFormat/getTimeFormat würden die Anzeige der Hülle von der Systemeinstellung abhängig machen."""
        for name, text in self.java.items():
            self.assertNotRegex(text, r"is24HourFormat|DateFormat\.get(Time|Date|Long|Medium)", name)

    def test_dauer_aus_millisekunden_nicht_aus_uhrzeiten(self):
        """In der doppelten Stunde (25.10.2026, 02:00 bis 03:00) zählt die Dauer nur über echte Millisekunden: Die Zeitzone der Anzeige ist ein fester Versatz,
        gerechnet aus Millisekunden seit 1970 (Durchgang 11: die Uhr des Startbildschirms zählt, ohne SimpleDateFormat oder Calendar; Zahlen in WidgetDauerAnzeige)."""
        rumpf = _rumpf(self.java["Widget.java"], "static String dauerZone(long beginn)")
        self.assertRegex(rumpf, r"beginn\s*/\s*MINUTE_MS\s*%\s*TAG_MINUTEN")
        self.assertNotIn("SimpleDateFormat", rumpf)
        self.assertNotIn("Calendar", rumpf)

    def test_dauer_nie_negativ(self):
        """Eine Uhr, deren Beginn nach „jetzt“ liegt (Uhr des Geräts zurückgestellt), zeigt 00:00 statt 23:59 (Beginn höchstens bis jetzt, Zahlen in WidgetDauerAnzeige)."""
        self.assertIn("dauerZone(Math.min(beginn, System.currentTimeMillis()))", self.java["Widget.java"])

    def test_meldung_zaehlt_ab_beginn_ueber_die_systemuhr(self):
        """Die laufende Benachrichtigung nutzt setWhen(beginn) mit Chronometer, nicht einen selbst gerechneten Text."""
        text = self.java["Uhrmeldung.java"]
        self.assertRegex(text, r"setWhen\(beginn\)\.setShowWhen\(true\)\.setUsesChronometer\(true\)")

    def test_tagesvergleich_aus_datum_nicht_aus_24_stunden(self):
        """„Heute“ ist der Kalendertag der Ortszeit (yyyyMMdd), nicht „weniger als 24 Stunden her“ (Zeitumstellung: 23 oder 25 Stunden)."""
        for name, kopf in (("Widget.java", "private static boolean istHeute("), ("Erinnerung.java", "private static boolean heuteOderSpaeter(")):
            rumpf = _rumpf(self.java[name], kopf)
            self.assertIn("SimpleDateFormat", rumpf, name)
            self.assertNotRegex(rumpf, r"24\s*\*\s*60|86400|DAY_MS", name)

    def test_uhrmeldung_fremd_prueft_uhrzeit_streng(self):
        """Nur hh:mm von 00:00 bis 23:59 kommt in den Titel; 24:00, 7:5 oder Text mit Zeilenumbruch bleiben draussen."""
        text = self.java["Uhrmeldung.java"]
        self.assertIn('Pattern.compile("([01]\\\\d|2[0-3]):[0-5]\\\\d")', text)
        self.assertRegex(text, r"UHRZEIT\.matcher\(seit\)\.matches\(\)")

    def test_erinnerung_ende_nie_ueber_mitternacht_mit_falschem_tag(self):
        """Das Ende der Regelarbeitszeit wird als Uhrzeit des geplanten Zeitpunkts minus eine Minute gezeigt (23:59 bei 00:00, nicht 24:-1)."""
        text = self.java["Erinnerung.java"]
        self.assertRegex(text, r"long ende = geplanterZeitpunkt\(c\) - MINUTE_MS;")
        self.assertRegex(text, r"Widget\.format\(c, \"HH:mm\"\)\.format\(new Date\(ende\)\)")


class Systemeinstellungen(unittest.TestCase):
    """Benachrichtigungen aus, Alarme verboten, Sprache und RTL, Anzeigegröße, geteilter Bildschirm."""

    def setUp(self):
        """Liest alle Java-Dateien ohne Kommentare und das Manifest."""
        self.java = _alle_java()
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")

    def test_ohne_benachrichtigungen_kein_zeigen_und_kein_absturz(self):
        """Alle drei Wege (Erinnerung, laufende Meldung, fremde Uhr) prüfen areNotificationsEnabled vor notify()."""
        for name in ("Erinnerung.java", "Uhrmeldung.java"):
            text = self.java[name]
            self.assertEqual(len(re.findall(r"\.notify\(", text)), len(re.findall(r"areNotificationsEnabled\(\)", text)), name)

    def test_alarm_ohne_recht_faellt_auf_fenster_zurueck(self):
        """Ist „Alarme und Erinnerungen“ verboten, geht die Erinnerung per setWindow; setExact… steht nur im Zweig mit bestehendem Recht."""
        rumpf = _rumpf(self.java["Erinnerung.java"], "private static void wecken(Context c, long z)")
        self.assertRegex(rumpf, r"if \(Build\.VERSION\.SDK_INT < 31 \|\| a\.canScheduleExactAlarms\(\)\) \{\s*try \{\s*a\.setExactAndAllowWhileIdle")
        self.assertIn("a.setWindow(", rumpf)
        self.assertIn("a.setAndAllowWhileIdle(", rumpf)

    def test_manifest_verlangt_nur_schedule_exact_alarm(self):
        """Entscheidung des Entwicklers 27.12.2026: genau das eine Recht SCHEDULE_EXACT_ALARM (die Person erlaubt es selbst); USE_EXACT_ALARM bleibt verboten."""
        self.assertEqual(re.findall(r'<uses-permission android:name="([^"]*EXACT_ALARM)"', self.manifest), ["android.permission.SCHEDULE_EXACT_ALARM"])
        self.assertNotIn("USE_EXACT_ALARM", self.manifest)

    def test_widget_alarm_ist_ungenau(self):
        """Der Minutentakt des Widgets nutzt setRepeating (ungenau) und braucht kein Alarmrecht, kein setExact."""
        self.assertNotRegex(self.java["Widget.java"], r"setExact")

    def test_kein_hintergrunddienst(self):
        """Eingeschränkter Hintergrund: keine eigene Service-Klasse und kein startService/startForegroundService."""
        self.assertNotRegex(self.manifest, r"<service\b")
        for name, text in self.java.items():
            self.assertNotRegex(text, r"startForegroundService|startService\(", name)

    def test_rtl_ist_bewusst_aus_und_bleibt_es(self):
        """supportsRtl=false: Arabisch spiegelt die Hülle nicht, die Seite (WebView) legt ihre Richtung selbst fest; kein Layout mit start/end allein."""
        self.assertIn('android:supportsRtl="false"', self.manifest)

    def test_layout_aenderungen_ohne_neustart(self):
        """Drehen, geteilter Bildschirm, Schriftgröße, Anzeigegröße (density) und Dunkelmodus bauen die Activity nicht neu auf."""
        for merkmal in ("orientation", "screenSize", "screenLayout", "smallestScreenSize", "density", "fontScale", "uiMode"):
            self.assertRegex(self.manifest, r'configChanges="[^"]*\b%s\b' % merkmal)

    def test_ohne_locale_aenderung_bleibt_texte_deutsch(self):
        """Die Hülle ist nur deutsch: genau ein Ordner values ohne Sprachzusatz (kein values-ar, values-en), sonst gäbe es halb übersetzte Texte."""
        res = os.path.join(HAUPT, "res")
        sprachen = [d for d in os.listdir(res) if re.fullmatch(r"values-[a-z]{2}(-r[A-Z]{2})?", d)]
        self.assertEqual(sprachen, [])

    def test_strings_ohne_zahlformat(self):
        """strings.xml nimmt nur %1$s (Text), nie %d oder %f: Zahlen kämen sonst mit den Ziffern des Systems in die Texte."""
        xml = _lesen(HAUPT, "res", "values", "strings.xml")
        self.assertNotRegex(xml, r"%(\d\$)?[dfxXeEgG]")


ERLAUBTE_LOESCHER = ("private static void herunterladen(", "private static void fremdeEntfernte(")


def _fremde_loeschaufrufe(wolke):
    """Zählt `.delete()` außerhalb der Rümpfe von herunterladen (halbe Teil-Datei) und fremdeEntfernte (fremde Sync-Datei)."""
    rest = wolke
    for kopf in ERLAUBTE_LOESCHER:
        rest = rest.replace(_rumpf(wolke, kopf), "")
    return len(re.findall(r"\.delete\(\)", rest))


class CloudOrdnerWeg(unittest.TestCase):
    """Ordner gelöscht oder Recht entzogen: verständliche Meldung, kein Absturz, kein Datenverlust."""

    def setUp(self):
        """Liest Wolke.java und MainActivity.java ohne Kommentare."""
        self.wolke = _ohne_kommentare(_lesen(JAVA_ORDNER, "Wolke.java"))
        self.haupt = _ohne_kommentare(_lesen(JAVA_ORDNER, "MainActivity.java"))

    def test_uebertragen_faengt_ausnahmen_und_meldet_false(self):
        """Eine SecurityException (Recht entzogen) oder IllegalArgumentException (Ordner weg) endet in false, nicht im Absturz."""
        rumpf = _rumpf(self.wolke, "static synchronized boolean uebertragen(")
        self.assertRegex(rumpf, r"catch \(IOException \| RuntimeException e\)\s*\{[^}]*return false;")

    def test_loeschen_nur_bei_lesbarer_antwort(self):
        """Fehlt der Ordner (leere oder null-Antwort), löscht die App weder lokal noch im Ordner: null wirft, leer sperrt fremdeEntfernte."""
        rumpf = _rumpf(self.wolke, "static synchronized boolean uebertragen(")
        self.assertRegex(rumpf, r"if \(z == null\)\s*\{[^}]*throw new IOException")
        self.assertRegex(rumpf, r"if \(!fern\.isEmpty\(\)\)\s*\{\s*fremdeEntfernte\(")

    def test_lokales_aufraeumen_nicht_bei_leerer_antwort(self):
        """Das Löschen eigener Sicherungen im Ordner („lokal aufgeräumt“) läuft nur für Dateien, die der Ordner gemeldet hat (Schleife über fern)."""
        rumpf = _rumpf(self.wolke, "static synchronized boolean uebertragen(")
        self.assertRegex(rumpf, r"for \(Map\.Entry<String, String\[\]> e : fern\.entrySet\(\)\)[^}]*eigene\(name, geraet\)")

    def test_lokale_daten_werden_nie_durch_den_ordner_geloescht(self):
        """Gelöscht wird lokal nur eine fremde Sync-Datei (fremdeEntfernte), nie eine eigene Sicherung oder die Datenbank."""
        rumpf = _rumpf(self.wolke, "private static void fremdeEntfernte(")
        self.assertIn("SYNC_DATEI.matcher(name).matches()", rumpf)
        self.assertEqual(_fremde_loeschaufrufe(self.wolke), 0)

    def test_loeschwaechter_wird_rot_bei_kaputter_datei(self):
        """Gegenprobe: eine Kopie mit zusätzlichem .delete() in uebertragen (Text davor beliebig) lässt den Wächter anschlagen."""
        kaputt = re.sub(r"(static synchronized boolean uebertragen\([^)]*\)\s*\{)", r"\1 teil.delete();", self.wolke, count=1)
        self.assertNotEqual(kaputt, self.wolke)
        self.assertGreater(_fremde_loeschaufrufe(kaputt), 0)

    def test_ordnerwahl_ohne_dauerhaftes_recht_wird_abgelehnt(self):
        """Gibt der Anbieter kein bleibendes Recht, wird der Ordner nicht gemerkt (sonst Fehler bei jedem Start) und es erscheint eine Meldung."""
        rumpf = _rumpf(self.haupt, "protected void onActivityResult(")
        self.assertRegex(rumpf, r"catch \(SecurityException keineDauerhafteFreigabe\)\s*\{[^}]*ordner_fehler[^}]*return;")

    def test_gemerkter_ordner_wird_nicht_beim_start_ohne_recht_gelesen(self):
        """Der Start liest den gemerkten Ordner nur als Zeichenkette; ein Recht-Fehler kommt erst beim Übertragen, nie vor dem Dienststart."""
        start = self.haupt.split("new Thread(() -> {")[1].split('"start").start()')[0]
        self.assertNotIn("getContentResolver", start)
        self.assertNotIn("DocumentsContract", start)

    def test_meldung_ohne_einzelheiten(self):
        """Das Protokoll nennt nur den Klassennamen der Ausnahme, nie Pfad, Ordneradresse oder Dateinamen (Fehlermeldungen ohne interne Details)."""
        rumpf = _rumpf(self.wolke, "static synchronized boolean uebertragen(")
        logzeile = re.search(r"Log\.w\(TAG, ([^;]*)\);\s*return false", rumpf).group(1)
        self.assertEqual(logzeile, '"Übertragen in den Ordner fehlgeschlagen: " + e.getClass().getSimpleName()')

    def test_hochladen_ohne_halbe_datei_bei_fehlendem_ordner(self):
        """Neue Dateien gehen zuerst als .teil hinauf; kann das Umbenennen nicht, wird das Teil gelöscht, nicht stehen gelassen."""
        rumpf = _rumpf(self.wolke, "private static void hochladen(")
        self.assertIn("name + TEIL", rumpf)
        self.assertIn("DocumentsContract.deleteDocument(r, teil)", rumpf)


if __name__ == "__main__":
    unittest.main()
