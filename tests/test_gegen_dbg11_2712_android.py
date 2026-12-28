# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 11 (27.12.2026) zur Android-Fassung: Widget im Akku-Sparmodus.

Kein Gerät: geprüft wird der Text von Layout, Java, Manifest und Doku. Ziel der Behebung: Die Dauer im Widget zählt der Startbildschirm selbst weiter
(TextClock oder Chronometer in RemoteViews), ohne Alarm und ohne neues Recht. Alle Daten sind erfunden."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WIDGET_JAVA = os.path.join(HAUPT, "java", "de", "zeiterfassung", "app", "Widget.java")
WIDGET_XML = os.path.join(HAUPT, "res", "layout", "widget.xml")
MANIFEST = os.path.join(HAUPT, "AndroidManifest.xml")
SELBSTZAEHLER = ("TextClock", "Chronometer")
ERLAUBTE_RECHTE = {"SCHEDULE_EXACT_ALARM", "INTERNET", "ACCESS_LOCAL_NETWORK", "CAMERA", "POST_NOTIFICATIONS", "RECEIVE_BOOT_COMPLETED",
                   "REQUEST_INSTALL_PACKAGES", "UPDATE_PACKAGES_WITHOUT_USER_ACTION"}


def _dauer_ansicht() -> str:
    """Das XML-Element mit der Kennung widget_dauer aus dem Layout (leer, wenn es fehlt)."""
    m = re.search(r"<(\w+)\s[^<]*?android:id=\"@\+id/widget_dauer\"[^>]*>", _lesen(WIDGET_XML), flags=re.S)
    return m.group(0) if m else ""


class DauerZaehltDerStartbildschirm(unittest.TestCase):
    """Rot, solange die Dauer ein TextView ist, den ein Minutentakt-Alarm neu beschreibt."""

    def test_dauer_ist_selbstzaehlende_ansicht(self):
        """widget_dauer ist TextClock oder Chronometer: Die Anzeige zählt im Sparmodus weiter, auch ohne Alarm der App."""
        self.assertTrue(any(_dauer_ansicht().startswith("<" + n) for n in SELBSTZAEHLER), _dauer_ansicht()[:40])

    def test_kein_alarm_im_widget(self):
        """Kein Minutentakt mehr: nur der einmalige Alarm an der Tagesgrenze (set, kein Wecken) bleibt, für den Wechsel auf das Chronometer."""
        java = _ohne_kommentare(_lesen(WIDGET_JAVA))
        for rest in ("setRepeating", "setAndAllowWhileIdle", "setExact", "WIDGET_MINUTE"):
            self.assertNotIn(rest, java, rest)
        self.assertIn("a.set(AlarmManager.RTC, ende, p)", java)

    def test_dauer_wird_nicht_mehr_als_text_gesetzt(self):
        """Eine selbstzählende Ansicht bekommt Zeitbasis oder Zeitzone, nie einen festen Text (der würde im Sparmodus veralten)."""
        java = _ohne_kommentare(_lesen(WIDGET_JAVA))
        self.assertNotIn("setTextViewText(R.id.widget_dauer", java)

    def test_vorlesetext_nennt_keine_feste_dauer(self):
        """contentDescription der Dauer enthält keinen berechneten Wert (veraltet im Sparmodus): kein String-Format mit der Dauer."""
        java = _ohne_kommentare(_lesen(WIDGET_JAVA))
        self.assertNotRegex(java, r"setContentDescription\(R\.id\.widget_dauer,\s*c\.getString\(R\.string\.widget_dauer_name,\s*\w*dauer")

    def test_dauer_nur_bei_laufender_uhr_sichtbar(self):
        """Ohne laufende Uhr und in der Pause bleibt die Dauer verborgen (kein zählender Rest nach Gehen oder Pause)."""
        ansicht = _rumpf(_ohne_kommentare(_lesen(WIDGET_JAVA)), "private static RemoteViews ansicht(Context c, int hoehe) {")
        self.assertIn("boolean kurz = laeuft && ", ansicht)
        self.assertIn("setViewVisibility(R.id.widget_dauer, kurz ? View.VISIBLE : View.GONE)", ansicht)
        self.assertIn("setViewVisibility(R.id.widget_dauer_lang, laeuft && !kurz ? View.VISIBLE : View.GONE)", ansicht)


class KeinNeuesRecht(unittest.TestCase):
    """Die Behebung braucht kein Recht und keinen Dienst."""

    def test_rechte_unveraendert(self):
        """Das Manifest verlangt nur die bekannten Rechte."""
        rechte = set(re.findall(r'uses-permission[^>]*android:name="android\.permission\.(\w+)"', _lesen(MANIFEST)))
        self.assertLessEqual(rechte, ERLAUBTE_RECHTE)

    def test_kein_dauerbetrieb_dienst(self):
        """Kein Vordergrunddienst und kein Wake-Lock für das Widget."""
        manifest = _lesen(MANIFEST)
        self.assertNotIn("FOREGROUND_SERVICE", manifest)
        self.assertNotIn("WAKE_LOCK", manifest)


class DokuFolgt(unittest.TestCase):
    """Nach der Behebung steht der Punkt nicht mehr als „Bekannt“ in der Doku."""

    def test_readme_ohne_minutentakt_alarm(self):
        """mobil/README.md beschreibt keinen Minutentakt über AlarmManager.RTC mehr."""
        self.assertNotIn("Minutentakt läuft nur bei laufender Uhr über `AlarmManager.RTC`", _lesen(WURZEL, "mobil", "README.md"))


if __name__ == "__main__":
    unittest.main()
