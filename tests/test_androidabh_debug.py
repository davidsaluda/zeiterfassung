# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Startbildschirm-Widget der Android-Fassung (Debugging 29.11.2026, androidabh): Kommen, Gehen und laufende Zeit.
Das Widget bucht nie selbst: Seine Knöpfe öffnen die App mit einem der drei festen Kurzbefehle. Den Stand der Uhr meldet die eigene Seite
über die Hülle; ins Widget kommen nur feste Texte aus strings.xml und die Zeit. Kein Netz, keine neue Bibliothek, kein neues Recht."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_hilfe import hilfe  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = (HAUPT, "java", "de", "zeiterfassung", "app")
WURZEL = os.path.join(os.path.dirname(__file__), "..")


class WidgetManifest(unittest.TestCase):
    """Empfänger nur für das System, ohne neues Recht, ohne Takt im Hintergrund."""

    def setUp(self):
        """Liest AndroidManifest.xml."""
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")

    def test_empfaenger_nicht_exportiert_nur_update(self):
        empfaenger = self.manifest.split('<receiver')[1].split("</receiver>")[0]
        self.assertIn('android:name=".Widget"', empfaenger)
        self.assertIn('android:exported="false"', empfaenger)
        self.assertEqual(re.findall(r'<action android:name="([^"]+)"', empfaenger), ["android.appwidget.action.APPWIDGET_UPDATE"])
        self.assertIn('android:name="android.appwidget.provider" android:resource="@xml/widget"', empfaenger)

    def test_keine_neuen_rechte(self):
        # Das Widget bringt kein Recht mit; die zwei letzten gehören zur Erinnerung „Gehen vergessen?“ (Benachrichtigung, Neuplanen nach dem Neustart,
        # Entscheidung des Entwicklers 29.11.2026, tests/test_gehen_erinnerung_android.py). ACCESS_LOCAL_NETWORK gehört zur Zielstufe 37 (eigenes Netz,
        # Entscheidung des Entwicklers 30.11.2026, tests/test_lokales_netz_android.py), nicht zum Widget.
        self.assertEqual(re.findall(r'<uses-permission android:name="([^"]+)"', self.manifest),
                         ["android.permission.INTERNET", "android.permission.ACCESS_LOCAL_NETWORK", "android.permission.CAMERA", "android.permission.POST_NOTIFICATIONS",
                          "android.permission.RECEIVE_BOOT_COMPLETED", "android.permission.SCHEDULE_EXACT_ALARM", "android.permission.REQUEST_INSTALL_PACKAGES",
                          "android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION"])     # Selbst-Update (Auftrag 08.12.2026, tests/test_android_update_0812.py)

    def test_kein_regelmaessiger_takt(self):
        info = _lesen(HAUPT, "res", "xml", "widget.xml")
        self.assertIn('android:updatePeriodMillis="0"', info)
        self.assertIn('android:initialLayout="@layout/widget"', info)
        self.assertIn('android:widgetCategory="home_screen"', info)


class WidgetKlasse(unittest.TestCase):
    """Widget.java: nur feste Kurzbefehle, unveränderliche PendingIntents, kein Netz, einmaliger Alarm bei 24 Stunden nur bei laufender Uhr, ohne Wecken."""

    def setUp(self):
        """Liest Widget.java einmal roh und einmal ohne Kommentare."""
        self.roh = _lesen(*JAVA, "Widget.java")
        self.java = _ohne_kommentare(self.roh)

    def test_urheberkopf(self):
        self.assertTrue(self.roh.startswith("// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE)."))

    def test_kein_netz(self):
        for verboten in ("java.net", "HttpURLConnection", "Socket", "URL(", "WebView"):
            self.assertNotIn(verboten, self.java)

    def test_knoepfe_nur_feste_kurzbefehle(self):
        self.assertIn("MainActivity.KURZBEFEHL", self.java)
        self.assertIn("MainActivity.KURZBEFEHL_EXTRA", self.java)
        self.assertEqual(re.findall(r'knopf\(c, v, R\.id\.\w+, "([^"]+)"\)', self.java), ["kommen_ho", "kommen_dst", "gehen", "pause", "weiter"])
        self.assertIn("PendingIntent.FLAG_IMMUTABLE", self.java)
        self.assertNotIn("FLAG_MUTABLE", self.java)

    def test_flaeche_holt_laufende_app_nach_vorn(self):
        """Tipp auf die Fläche wie auf das App-Symbol (MAIN/LAUNCHER): eine offene App kommt nach vorn, statt eine zweite Activity zu stapeln."""
        self.assertIn("setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)", self.java)

    def test_grenzalarm_ohne_wecken(self):
        self.assertIn("AlarmManager.RTC,", self.java)
        self.assertNotIn("RTC_WAKEUP", self.java)
        self.assertNotIn("ELAPSED_REALTIME_WAKEUP", self.java)
        self.assertNotIn("setExact", self.java)
        self.assertIn(".cancel(", self.java)                                    # ohne laufende Uhr kein Alarm

    def test_stand_nur_gepruefte_werte(self):
        setzen = _rumpf(self.java, "static void uhrSetzen(Context c, long beginn, String art, long pause, long soll, boolean meldung) {")
        self.assertIn("ORTE", setzen)                                           # Ort nur aus der festen Liste
        self.assertIn("System.currentTimeMillis()", setzen)                     # Beginn nicht in der Zukunft
        self.assertIn("e.getLong(BEGINN, 0) != neu", setzen)                    # ohne Änderung nichts schreiben
        self.assertIn('ORTE = {"ho", "dst"}', self.java)

    def test_texte_aus_strings(self):
        texte = _lesen(HAUPT, "res", "values", "strings.xml")
        for name in ("widget_name", "widget_keine_uhr", "widget_ort_ho", "widget_ort_dst", "widget_seit"):
            self.assertIn(f'<string name="{name}">', texte)
        self.assertNotRegex(_lesen(HAUPT, "res", "layout", "widget.xml"), r'android:text="[^@]')


class WidgetMeldung(unittest.TestCase):
    """Die Seite meldet den Stand über die Hülle; außerhalb von Android fehlt die Hülle und nichts passiert."""

    def test_huelle_nimmt_nur_zahl_und_ort(self):
        java = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))
        self.assertIn("public void uhrMelden(long beginn, String art, long pause, long soll, boolean meldung) {", java)
        self.assertIn("Widget.uhrSetzen(getApplicationContext(), beginn, art, pause, soll, meldung)", java)

    def test_seite_meldet_bei_jeder_anzeige(self):
        js = _lesen(WURZEL, "app", "web", "stempeluhr.js")
        anzeige = js.split("function stempelAnzeige() {")[1].split("\n}")[0]
        self.assertIn("widgetMelden(", anzeige)
        melden = js.split("function widgetMelden(")[1].split("\n}")[0]
        self.assertIn("window.ZeiterfassungHuelle?.uhrMelden", melden)
        self.assertIn("try", melden)


class WidgetDoku(unittest.TestCase):
    """Hilfe-Eintrag nur unter Android, Anleitung in mobil/README."""

    def test_hilfe_nur_android(self):
        self.assertIn("widget", hilfe(plattform="android")["schluessel"])
        self.assertNotIn("widget", hilfe(plattform="desktop")["schluessel"])
        self.assertNotIn("widget", hilfe(plattform="browser")["schluessel"])

    def test_readme(self):
        self.assertIn("Widget", _lesen(WURZEL, "mobil", "README.md"))

    def test_hilfe_nennt_keine_einschraenkung_im_akku_sparmodus_mehr(self):
        """Durchgang 11: Die Dauer zählt der Startbildschirm selbst (TextClock), auch im Akku-Sparmodus; der alte Hinweis „zeigt sie erst wieder“ ist weg."""
        js = _lesen(WURZEL, "app", "web", "seiten", "hilfe.js")
        self.assertNotIn("Sparmodus", js[js.index("widget: {titel"):js.index("\n", js.index("widget: {titel"))])


if __name__ == "__main__":
    unittest.main()
