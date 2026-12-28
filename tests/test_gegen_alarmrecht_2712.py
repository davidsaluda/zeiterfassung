# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Recht SCHEDULE_EXACT_ALARM der Android-Hülle (Entscheidung des Entwicklers 27.12.2026): genau dieses Recht, nie USE_EXACT_ALARM;
genaue Alarme nur mit erteiltem Recht und ohne SecurityException; Neustellen beim Erteilen; Hinweis mit Knopf nur in der Android-App.
Die Namen der neuen Brückenmethoden sind nicht festgelegt: die Tests suchen sie am Inhalt (Absicht der Brücke), nicht am Namen.
Der Rechenkern (Mitternacht, Jahreswechsel, Schaltjahr, Teilzeit) bleibt unberührt: erinnerungMelden meldet weiter nur einen Zeitpunkt, siehe
test_gehen_erinnerung_android.py; hier nur die Grenzfälle der Hülle (0 = löschen, unplausibler Zeitpunkt, Rechteentzug)."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = (HAUPT, "java", "de", "zeiterfassung", "app")
RECHT = "android.permission.SCHEDULE_EXACT_ALARM"
ZUSTAND_AKTION = "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED"
HINWEIS_KNOPF = "Pünktlich erinnern erlauben"


def _bruecke(haupt: str) -> dict:
    """Alle @JavascriptInterface-Methoden von MainActivity: Name -> Rumpf (bis zur nächsten Methode der Brücke)."""
    teile = haupt.split("@android.webkit.JavascriptInterface")[1:]
    ergebnis = {}
    for teil in teile:
        treffer = re.match(r"\s*public\s+\S+\s+(\w+)\(", teil)
        if treffer:
            ergebnis[treffer.group(1)] = teil.split("\n            }")[0]
    return ergebnis


class RechtImManifest(unittest.TestCase):
    """Punkt 1 und 4: genau ein Recht, mit Grund, das andere bleibt verboten."""

    def setUp(self):
        """Liest AndroidManifest.xml (mit und ohne Kommentare)."""
        self.roh = _lesen(HAUPT, "AndroidManifest.xml")
        self.rechte = re.findall(r'<uses-permission android:name="([^"]+)"', self.roh)

    def test_schedule_exact_alarm_genau_einmal(self):
        self.assertEqual(self.rechte.count(RECHT), 1)

    def test_use_exact_alarm_bleibt_verboten(self):
        self.assertNotIn("USE_EXACT_ALARM", self.roh)

    def test_kommentar_nennt_den_grund(self):
        """Kurzer Kommentar direkt vor dem Recht (warum), nicht nur die Zeile."""
        vor = self.roh.split('<uses-permission android:name="' + RECHT)[0].rstrip()
        self.assertTrue(vor.endswith("-->") or "<!--" in vor.split("\n")[-1] or re.search(r"-->\s*$", vor), "Kommentar vor dem Recht fehlt")

    def test_kein_weiteres_neues_recht(self):
        """Nur dieses eine Recht kommt dazu; der Bestand bleibt (nichts Zusätzliches wie WAKE_LOCK, FOREGROUND_SERVICE, SYSTEM_ALERT_WINDOW)."""
        erlaubt = {"INTERNET", "ACCESS_LOCAL_NETWORK", "CAMERA", "POST_NOTIFICATIONS", "RECEIVE_BOOT_COMPLETED", "REQUEST_INSTALL_PACKAGES",
                   "UPDATE_PACKAGES_WITHOUT_USER_ACTION", "SCHEDULE_EXACT_ALARM"}
        gefunden = {r.rsplit(".", 1)[1] for r in self.rechte}
        self.assertLessEqual(gefunden, erlaubt)

    def test_empfaenger_hoert_auf_rechteaenderung_und_bleibt_privat(self):
        """Punkt 2: Erteilen löst ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED aus; der Empfänger bleibt nicht exportiert."""
        empfaenger = [r.split("</receiver>")[0] for r in self.roh.split("<receiver") if 'android:name=".Erinnerung"' in r]
        self.assertEqual(len(empfaenger), 1)
        self.assertIn('android:exported="false"', empfaenger[0])
        self.assertEqual(sorted(re.findall(r'<action android:name="([^"]+)"', empfaenger[0])),
                         sorted(["android.intent.action.BOOT_COMPLETED", "android.intent.action.MY_PACKAGE_REPLACED", ZUSTAND_AKTION]))


class GenauerAlarmInDerHuelle(unittest.TestCase):
    """Punkt 1 und 2: API-Abfragen, keine SecurityException, Neustellen beim Erteilen, Rückfall nach dem Entziehen."""

    def setUp(self):
        """Liest Erinnerung.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.wecken = _rumpf(self.java, "private static void wecken(Context c, long z)")

    def test_genau_nur_mit_api_und_recht(self):
        """Vor Android 12 (API 31) gibt es canScheduleExactAlarms nicht: erst SDK_INT prüfen (Kurzschluss), dann das Recht."""
        self.assertRegex(self.wecken, r"SDK_INT < 31 \|\| a\.canScheduleExactAlarms\(\)")

    def test_entzug_zwischen_abfrage_und_stellen_wirft_nicht(self):
        """Wird das Recht zwischen Abfrage und Stellen entzogen, wirft setExact… SecurityException: sie wird gefangen und es gilt der Fensterweg."""
        self.assertIn("catch (SecurityException", self.wecken)
        fang = self.wecken.split("catch (SecurityException")[1]
        self.assertIn("setWindow(", fang)

    def test_ungenauer_alarm_bleibt_als_zweiter_weg(self):
        """Ohne Recht bleibt es bei den zwei ungenauen Alarmen; mit Recht höchstens ein Alarm je Erinnerung zusätzlich (GENAU und RUHE, keine dritte Kennung)."""
        self.assertIn("a.setAndAllowWhileIdle(", self.wecken)
        self.assertEqual(set(re.findall(r"alarm\(c, (\w+)\)", self.wecken)), {"GENAU", "RUHE"})

    def test_kein_alarm_ohne_laufende_uhr(self):
        """Keine Aufwachvorgänge ohne laufende Uhr: Nur planen() und neuPlanen() rufen wecken; neuPlanen verlangt eine laufende Uhr (Widget.beginn > 0)."""
        aufrufer = re.findall(r"(?:static (?:synchronized )?\w+ (\w+)\([^)]*\) \{(?:(?!\n    (?:static|private|public|@)).)*?\bwecken\()", self.java, re.S)
        self.assertLessEqual(set(aufrufer), {"planen", "neuPlanen", "rechtGeaendert"})
        self.assertRegex(_rumpf(self.java, "static void neuPlanen(Context c)"), r"Widget\.beginn\(c\) > 0")

    def test_rechteaenderung_stellt_neu_nur_bei_laufender_uhr(self):
        """onReceive behandelt ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED wie einen Neustart des Alarms (neuPlanen: nur ungezeigt, nur laufende Uhr, nur heute/später)."""
        rumpf = _rumpf(self.java, "public void onReceive(Context c, Intent i)")
        self.assertIn("ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED", rumpf)
        zweig = rumpf.split("ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED")[1].split("} else")[0]
        self.assertRegex(zweig, r"neuPlanen\(c\)|wecken\(")

    def test_rechteaenderung_zweig_gegen_api_stufe_gesichert(self):
        """Die Konstante gibt es erst ab API 31: der Vergleich geht über die Zeichenkette oder ist mit SDK_INT geschützt (sonst NoSuchFieldError auf Android 7 bis 11)."""
        rumpf = _rumpf(self.java, "public void onReceive(Context c, Intent i)")
        # AlarmManager.ACTION_… ist eine static final String: javac setzt den Wert ein, auf Android 7 bis 11 gibt es keinen NoSuchFieldError
        self.assertTrue('"' + ZUSTAND_AKTION + '"' in _lesen(*JAVA, "Erinnerung.java") or "AlarmManager.ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED.equals(" in rumpf
                        or re.search(r"SDK_INT >= 31[^;]*ACTION_SCHEDULE_EXACT", rumpf))

    def test_alarm_kommt_weiter_ohne_aktion_an_und_aktion_wird_nicht_zum_zeigen(self):
        """Ein Rechtewechsel zeigt nie selbst eine Benachrichtigung (nur neu stellen): zeigen( steht nicht im Zweig der Rechteänderung."""
        rumpf = _rumpf(self.java, "public void onReceive(Context c, Intent i)")
        zweig = rumpf.split("ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED")[1].split("} else")[0]
        self.assertNotIn("zeigen(", zweig)

    def test_null_und_unplausibel_loeschen_weiter(self):
        """Grenzfall 0 Minuten / Mitternacht: Zeitpunkt 0 oder weiter als SPIELRAUM_MS weg löscht beide Alarme (unverändert)."""
        planen = _rumpf(self.java, "static synchronized void planen(Context c, long zeitpunkt)")
        self.assertIn("Math.abs(zeitpunkt - jetzt) <= SPIELRAUM_MS", planen)
        self.assertIn("cancel(alarm(c, GENAU))", planen)
        self.assertIn("cancel(alarm(c, RUHE))", planen)


class BrueckeZurSystemseite(unittest.TestCase):
    """Punkt 3 (Hülle): Frage nach dem Recht und Öffnen der Systemseite, nur von der eigenen Seite, nie von selbst."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare und ordnet die Brückenmethoden."""
        self.haupt = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))
        self.bruecke = _bruecke(self.haupt)
        self.oeffnen = [n for n, r in self.bruecke.items() if re.search(r"genau|exakt|alarm|puenktlich", n, re.I) and re.search(r"oeffnen|fragen|erlauben", n, re.I)]
        self.frage = [n for n, r in self.bruecke.items() if re.search(r"genau|exakt|alarm|puenktlich", n, re.I) and re.search(r"erlaubt|fehlt|darf|moeglich", n, re.I)]

    def test_brueckenmethoden_vorhanden(self):
        self.assertTrue(self.oeffnen, "Brücke zum Öffnen der Systemseite fehlt")
        self.assertTrue(self.frage, "Brücke zur Abfrage des Rechts fehlt")

    def test_nur_von_der_eigenen_seite(self):
        """Herkunftsprüfung wie bei updateErlaubt: ohne eigeneSeite() kein Öffnen und die Abfrage liefert nie „fehlt“."""
        for name in self.oeffnen + self.frage:
            self.assertIn("eigeneSeite()", self.bruecke[name], name)

    def test_kein_parameter_von_der_seite(self):
        """Die Seite reicht weder Paketname noch Adresse herein: Die Methoden haben keine Parameter."""
        for name in self.oeffnen + self.frage:
            self.assertRegex(self.haupt, rf"public \w+ {name}\(\)", name)

    def test_systemseite_mit_paketadresse_und_rueckfall(self):
        """ACTION_REQUEST_SCHEDULE_EXACT_ALARM mit package:-Adresse der eigenen App; gibt es die Seite nicht (ActivityNotFoundException), die App-Einstellungen."""
        text = self.haupt + _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.assertIn("ACTION_REQUEST_SCHEDULE_EXACT_ALARM", text)
        self.assertRegex(text, r'Uri\.parse\("package:" \+ (?:\w+\.)?getPackageName\(\)\)|Uri\.fromParts\("package", (?:\w+\.)?getPackageName\(\), null\)')
        self.assertIn("ActivityNotFoundException", text)
        self.assertIn("ACTION_APPLICATION_DETAILS_SETTINGS", text)

    def test_seite_nur_ab_android_12(self):
        """Vor API 31 gibt es die Seite nicht und das Recht ist nie „fehlend“: die Abfrage meldet dort nicht „fehlt“ (kein Hinweis)."""
        text = self.haupt + _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.assertRegex(text, r"SDK_INT [<>]=? 31")
        self.assertIn("canScheduleExactAlarms()", text)

    def test_kein_start_von_selbst(self):
        """Keine Aufforderung beim Start: Die Seite ACTION_REQUEST_SCHEDULE_EXACT_ALARM wird weder in onCreate noch in onResume noch in erinnerungMelden geöffnet."""
        for kopf in ("protected void onCreate(Bundle", "protected void onResume()"):
            if kopf in self.haupt:
                self.assertNotIn("ACTION_REQUEST_SCHEDULE_EXACT_ALARM", _rumpf(self.haupt, kopf), kopf)
        self.assertNotIn("ACTION_REQUEST_SCHEDULE_EXACT_ALARM", self.bruecke["erinnerungMelden"])
        self.assertNotIn("startActivity", self.bruecke["erinnerungMelden"])

    def test_erinnerung_melden_bleibt_eine_zahl(self):
        """Die Brücke nimmt weiter nur long zeitpunkt (kein neuer Eingabeweg)."""
        self.assertIn("public void erinnerungMelden(long zeitpunkt) {", self.haupt)


class HinweisInDerOberflaeche(unittest.TestCase):
    """Punkt 3 (Seite): Hinweis und Knopf nur in der Android-App, nur bei eingeschalteter Erinnerung und fehlendem Recht, 44 px, keine Dialoge."""

    def setUp(self):
        """Liest die Oberfläche als Bündel und die Einstellungsseite."""
        self.alles = webtext.lesen("app.js")
        self.arbeitszeit = webtext.lesen("seiten/einstellungen_arbeitszeit.js") if os.path.exists(os.path.join(webtext.WEB, "seiten", "einstellungen_arbeitszeit.js")) else ""

    def test_knopf_text(self):
        self.assertEqual(self.alles.count('"' + HINWEIS_KNOPF + '"'), 1)   # als Konstante; die Hilfe nennt den Knopf in Anführungszeichen „…“

    def test_nur_ueber_die_huelle_und_nie_im_browser(self):
        """Der Knopf hängt an der Brücke (window.ZeiterfassungHuelle?.…): ohne Hülle (Browser, Windows, Server, iPhone) nie ein Hinweis."""
        zeile = [z for z in self.alles.split("\n") if HINWEIS_KNOPF in z or "genauAlarm" in z or "GENAU_ALARM" in z]
        self.assertTrue(zeile)
        text = self.alles
        self.assertRegex(text, r"ZeiterfassungHuelle\?\.\w*(?:enau|xakt|larm|uenktlich)\w*\?\.\(\)\s*===\s*false|ZeiterfassungHuelle\?\.\w*(?:enau|xakt|larm|uenktlich)\w*\?\.\(\)")

    def test_hinweis_haengt_an_der_erinnerung(self):
        """Nur sichtbar, wenn das Modul „Gehen vergessen?“ an ist und der Schalter der Erinnerung (gehen_hinweis_regelzeit) nicht aus ist."""
        stelle = self.arbeitszeit.split("alarmRechtHinweis()")[0][-1500:] if "alarmRechtHinweis()" in self.arbeitszeit else ""
        self.assertIn("gehen_vergessen", self.arbeitszeit)
        self.assertTrue(stelle, "Knopf steht nicht an der Stelle der Erinnerung in einstellungen_arbeitszeit.js")
        self.assertRegex(stelle, r'data-modul="gehen_vergessen"|modulAn\("gehen_vergessen"\)')
        self.assertIn("gehen_hinweis_regelzeit", stelle)

    def test_knopf_ruft_nur_die_bruecke_ohne_dialog(self):
        """Kein confirm/alert/prompt, kein Aufruf beim Laden: der Knopf geht über kl("…") wie die anderen Aktionen."""
        aufruf = re.search(r'kl\("(\w+)"\)\}>\$\{ALARM_RECHT_KNOPF\}', self.alles)
        self.assertTrue(aufruf, "Knopf nutzt nicht kl(...)")
        for verboten in ("confirm(", "alert(", "prompt("):
            self.assertNotIn(verboten, webtext.block(self.alles, f"function {aufruf.group(1)}(") if f"function {aufruf.group(1)}(" in self.alles else "")

    def test_text_deutsch_kurz_ohne_innerhtml(self):
        """Hinweis wird als fester Text gebaut (keine Daten vom Gerät in innerHTML)."""
        satz = re.search(r'const ALARM_RECHT_HINWEIS = "([^"]+)";', self.alles)
        self.assertTrue(satz, "Satz vor dem Knopf fehlt")
        self.assertLessEqual(len(satz.group(1)), 220)
        self.assertNotIn("${", satz.group(1))
        self.assertRegex(self.alles, r'<p class="hinweis">\$\{ALARM_RECHT_HINWEIS\}</p>')

    def test_keine_andere_fassung_zeigt_hinweis(self):
        """Hilfe und Texte nennen den Knopf nur im Android-Zweig (in_android bzw. PLATTFORM === "android")."""
        hilfe = webtext.lesen("seiten/hilfe.js")
        self.assertIn("Pünktlich erinnern", hilfe)
        self.assertRegex(hilfe, r'gehen_meldung: \(\) => PLATTFORM === "android"')   # der Eintrag mit dem Knopf erscheint nur in der Android-App

    def test_touchflaeche_44px(self):
        """Der Knopf bekommt die Touch-Fläche (.knoepfe button, min-height 44) wie die übrigen Knöpfe in .knoepfe."""
        stil = webtext.lesen("style.css")
        self.assertRegex(stil, r"min-height:\s*(?:44px|var\(--touch[^)]*\))")
        self.assertRegex(self.alles, r'<div class="knoepfe[^"]*"><button type="button" \$\{kl\("\w+"\)\}>\$\{ALARM_RECHT_KNOPF\}')

    def test_design_zustand_vorhanden(self):
        """Neuer Zustand in werkzeuge/pruefen/zustaende/einstellungen.mjs, der den Hinweis zeigt (Hülle nachgestellt, Recht fehlt)."""
        text = _lesen(os.path.dirname(os.path.abspath(__file__)), "..", "werkzeuge", "pruefen", "zustaende", "einstellungen.mjs")
        self.assertRegex(text, r"(?i)genau|puenktlich|alarmrecht")


if __name__ == "__main__":
    unittest.main()
