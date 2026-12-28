# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Recht für genaue Alarme in der Android-App (Entscheidung des Entwicklers 27.12.2026): SCHEDULE_EXACT_ALARM, damit „Gehen vergessen?“ auch im
Tiefschlaf pünktlich kommt. Ohne die Erlaubnis bleibt alles wie vorher (zwei ungenaue Alarme). Die Oberfläche fragt nie von selbst, sie zeigt nur
in den Einstellungen der Erinnerung einen Hinweis mit Knopf."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_sicherheit_android import HAUPT, _block, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = (HAUPT, "java", "de", "zeiterfassung", "app")
AKTION_GEAENDERT = "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED"


class AlarmrechtHuelle(unittest.TestCase):
    """Manifest, Erinnerung.java und Brücke: Recht dazu, jeder Weg ohne Recht und ohne SecurityException."""

    def setUp(self):
        """Liest Manifest, Erinnerung.java und MainActivity.java (Java ohne Kommentare)."""
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.erinnerung = _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.haupt = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))

    def test_manifest_recht_mit_begruendung(self):
        """Das Recht steht mit einem Kommentar davor, der das Warum nennt."""
        self.assertRegex(self.manifest, r'<!--[^>]*pünktlich[^>]*-->\s*<uses-permission android:name="android\.permission\.SCHEDULE_EXACT_ALARM" */>')

    def test_empfaenger_hoert_auf_rechtswechsel(self):
        """Wird das Recht erteilt, stellt die Erinnerung sofort neu (Broadcast des Systems, Empfänger weiter nicht exportiert)."""
        empfaenger = [r.split("</receiver>")[0] for r in self.manifest.split("<receiver")[1:] if 'android:name=".Erinnerung"' in r][0]
        self.assertIn(f'<action android:name="{AKTION_GEAENDERT}" />', empfaenger)
        self.assertIn('android:exported="false"', empfaenger)
        rumpf = _rumpf(self.erinnerung, "public void onReceive(Context c, Intent i) {")
        self.assertRegex(rumpf, r"ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED\.equals\(aktion\)\) \{\s*neuPlanen\(c\);")

    def test_wecken_faellt_bei_entzogenem_recht_auf_fenster_zurueck(self):
        """Wird das Recht zwischen Abfrage und Stellen entzogen, fängt wecken() die SecurityException und plant im Fenster; RUHE bleibt immer."""
        rumpf = _rumpf(self.erinnerung, "private static void wecken(Context c, long z)")
        self.assertRegex(rumpf, r"try \{\s*a\.setExactAndAllowWhileIdle\(AlarmManager\.RTC_WAKEUP, z, alarm\(c, GENAU\)\);\s*return;\s*\} catch \(SecurityException e\)")
        self.assertIn("a.setWindow(", rumpf)
        self.assertIn("a.setAndAllowWhileIdle(", rumpf)
        self.assertEqual(len(re.findall(r"\.set\w*\(AlarmManager", rumpf)), 3)       # höchstens zwei Alarme je Erinnerung (GENAU entweder exakt oder Fenster, dazu RUHE) plus der Rückfall

    def test_genau_fehlt_nur_ab_android_12(self):
        """Der Hinweis erscheint nur ab Android 12 und nur ohne Recht; davor gibt es das Recht nicht (immer genau)."""
        rumpf = _rumpf(self.erinnerung, "static boolean genauFehlt(Context c)")
        self.assertRegex(rumpf, r"SDK_INT >= 31 && !c\.getSystemService\(AlarmManager\.class\)\.canScheduleExactAlarms\(\)")

    def test_bruecke_nur_von_der_eigenen_seite(self):
        """Beide Methoden prüfen die Herkunft der Seite (eigeneSeite), liefern nur einen Wahrheitswert und öffnen nur die Systemseite der eigenen App."""
        fehlt = _block(self.haupt, "public boolean alarmRechtFehlt() {")
        self.assertIn("eigeneSeite()", fehlt)
        self.assertIn("Erinnerung.genauFehlt(", fehlt)
        oeffnen = _block(self.haupt, "public void alarmRechtOeffnen() {")
        self.assertIn("eigeneSeite()", oeffnen)
        self.assertIn("runOnUiThread(", oeffnen)

    def test_systemseite_mit_rueckfall(self):
        """Öffnet ACTION_REQUEST_SCHEDULE_EXACT_ALARM mit der Adresse der App; fehlt die Seite, gehen die Einstellungen der App auf; vor Android 12 nichts."""
        rumpf = _block(self.haupt, "    void alarmRechtOeffnen() {")
        self.assertIn("SDK_INT < 31", rumpf)
        self.assertIn("ACTION_REQUEST_SCHEDULE_EXACT_ALARM", rumpf)
        self.assertIn('Uri.fromParts("package", getPackageName(), null)', rumpf)
        self.assertRegex(rumpf, r"catch \(ActivityNotFoundException e\) \{\s*einstellungenOeffnen\(\);")

    def test_kein_start_von_selbst(self):
        """Die Hülle öffnet die Systemseite nur aus der Brücke, nie in onCreate, onResume oder beim Planen."""
        self.assertEqual(len(re.findall(r"ACTION_REQUEST_SCHEDULE_EXACT_ALARM", self.haupt)), 1)
        self.assertNotIn("ACTION_REQUEST_SCHEDULE_EXACT_ALARM", self.erinnerung)
        self.assertEqual(len(re.findall(r"\balarmRechtOeffnen\(\)", self.haupt)), 3)       # Brücke, ihr Aufruf der Activity-Methode und diese selbst, mehr nicht

    def test_widget_unberuehrt(self):
        """Das Widget nutzt weiter keinen genauen Alarm."""
        self.assertNotRegex(_lesen(*JAVA, "Widget.java"), r"setExact|canScheduleExact")


def _knoten(programm: str) -> dict:
    """Führt programm in Node aus und gibt die JSON-Zeile seiner Ausgabe zurück."""
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "alarmrecht.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(programm)
        aus = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if aus.returncode:
        raise AssertionError(aus.stderr)
    return json.loads(aus.stdout)


class AlarmrechtOberflaeche(unittest.TestCase):
    """Hinweis und Knopf in den Einstellungen: nur Android, nur ohne Recht, nur bei eingeschalteter Erinnerung, bestehende Muster der Hülle."""

    def setUp(self):
        """Liest darstellung.js, anlauf.js und die Seite der Arbeitszeit."""
        self.darstellung = webtext.lesen("darstellung.js")
        self.anlauf = webtext.lesen("anlauf.js")
        self.zeit = webtext.lesen("seiten/einstellungen_arbeitszeit.js")

    def hinweis(self, huelle: str) -> str:
        """Ruft alarmRechtHinweis() aus darstellung.js mit der gegebenen Hülle (JS-Ausdruck) auf und gibt das HTML zurück."""
        prog = "\n".join([
            f"const window = {{ZeiterfassungHuelle: {huelle}}}; const kl = n => `data-klick=${{n}}`; const document = {{hidden: false}};",
            webtext.block(self.darstellung, "function alarmRechtFehlt("), webtext.block(self.darstellung, "function alarmRechtHinweis("),
            "console.log(JSON.stringify({html: alarmRechtHinweis()}));"])
        konstanten = "\n".join(m.group(0) for m in re.finditer(r"^const ALARM_RECHT_\w+ = .*$", self.darstellung, re.M))
        return _knoten(konstanten + "\n" + prog)["html"]

    def test_hinweis_mit_knopf_ohne_recht(self):
        html = self.hinweis("{alarmRechtFehlt: () => true}")
        self.assertIn("data-klick=alarmRechtOeffnen", html)
        self.assertIn("Pünktlich erinnern erlauben", html)
        self.assertEqual(html.count("<button"), 1)

    def test_kein_hinweis_mit_recht_oder_in_anderen_fassungen(self):
        for huelle in ("{alarmRechtFehlt: () => false}", "{}", "undefined"):
            self.assertEqual(self.hinweis(huelle), "", huelle)

    def test_hinweis_folgt_dem_schalter_live(self):
        """Die Karte der Arbeitszeit zeichnet den Hinweis immer, blendet ihn aber bei ausgeschalteter Erinnerung aus; der Schalter #r-gh blendet ihn beim Umlegen sofort ein oder aus."""
        self.assertRegex(self.zeit, r'id="alarm-recht-zeile"\$\{k\.gehen_hinweis_regelzeit !== false \? "" : " hidden"\}>\$\{alarmRechtHinweis\(\)\}')
        self.assertRegex(self.zeit, r'id="r-gh"[^>]*data-wechsel="alarmRechtZeigen"')
        self.assertRegex(self.zeit, r'function alarmRechtZeigen\(an\) \{[^}]*\$\("#alarm-recht-zeile"\)\.hidden = !an')
        self.assertIn("alarmRechtZeigen", self.anlauf.split("const WECHSEL = {")[1].split("};")[0])

    def test_aktion_und_rueckkehr_verdrahtet(self):
        """Knopf ist in AKTIONEN, die Rückkehr aus der Systemseite entfernt den Hinweis (wie beim Selbst-Update)."""
        self.assertIn("alarmRechtOeffnen", self.anlauf.split("const AKTIONEN = {")[1].split("};")[0])
        self.assertIn("beimSichtwechsel(alarmRechtPruefen)", self.anlauf)
        self.assertIn('window.ZeiterfassungHuelle?.alarmRechtOeffnen?.()', self.darstellung)

    def test_hilfe_nennt_das_recht(self):
        """Die Hilfe zur Erinnerung auf dem Handy erklärt das Recht und dass es freiwillig ist."""
        hilfe = webtext.lesen("seiten/hilfe.js")
        meldung = hilfe.split("  gehen_meldung: {")[1].split("\n")[0]
        self.assertIn("Pünktlich erinnern erlauben", meldung)
        self.assertIn("ohne die erlaubnis", meldung.lower())

    def test_datenschutz_nennt_das_recht(self):
        """Die Datenschutz-Aussage listet auch das freiwillige Recht „Alarme und Erinnerungen“ (kein Datenfluss, aber jedes Recht der Erinnerung)."""
        hilfe = webtext.lesen("seiten/hilfe.js")
        zeile = hilfe.split("  gehen_android_datenschutz: ")[1].split("\n")[0]
        self.assertIn("Alarme und Erinnerungen", zeile)
        self.assertIn("fragt nie von selbst", zeile)


if __name__ == "__main__":
    unittest.main()
