# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 9 (27.12.2026) zur Android-Fassung: Erinnerung „Gehen vergessen?“ und laufende Uhr im Dauerbetrieb.

Kein Gerät: geprüft werden die Regel der Seite für den Zeitpunkt (Node), der Rechenkern der laufenden Uhr über Mitternacht und den Jahreswechsel
mit einer gestellten Uhr und der Text der Java-Dateien (Rahmen, den jede Behebung der Doze-Verzögerung einhalten muss: keine neuen Rechte,
kein zusätzlicher Wecker ohne Löschen, kein Dauer-Wecken). Das Verhalten am Emulator steht in OPTIMIERUNG.md. Alle Daten sind erfunden.

Dazu die Wache über das Kontingent der Alarme: Im Akku-Sparmodus schiebt Android den Minutentakt des Widgets (`setRepeating`) auf; ein Takt mit
`setAndAllowWhileIdle` lief vier Minuten und nahm danach der Erinnerung das Kontingent (52 Minuten Verzug). Darum bleibt der Takt bei `setRepeating`."""
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from daten.db import Db  # noqa: E402
from test_gehen_erinnerung_android import JAVA, heute_laufend, melden  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

VERBOTENE_RECHTE = ("USE_EXACT_ALARM", "WAKE_LOCK", "FOREGROUND_SERVICE", "REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
                          "SYSTEM_ALERT_WINDOW", "ACCESS_FINE_LOCATION", "READ_PHONE_STATE")
ERLAUBTE_RECHTE = {"SCHEDULE_EXACT_ALARM", "INTERNET", "ACCESS_LOCAL_NETWORK", "CAMERA", "POST_NOTIFICATIONS", "RECEIVE_BOOT_COMPLETED", "REQUEST_INSTALL_PACKAGES",
                   "UPDATE_PACKAGES_WITHOUT_USER_ACTION"}
TAGE_OHNE_SOLL_TAG = {"Samstag": "2026-12-26", "Sonntag": "2026-12-27", "1. Weihnachtstag": "2026-12-25", "Neujahr": "2027-01-01",
                      "Schalttag": "2028-02-29"}


class ErinnerungTageArten(unittest.TestCase):
    """Die Seite meldet, solange die Uhr läuft, an jedem Tag gleich: Wochenende, Feiertag und Jahreswechsel sind keine Ausnahme (wer an einem freien Tag
    stempelt und Gehen vergisst, soll erinnert werden), ein Tag ohne laufende Uhr nie."""

    def test_jeder_tag_mit_laufender_uhr_erinnert_20_01(self):
        """Wochenende, Feiertage, Neujahr und Schalttag: Erinnerung um 20:01 des Starttags."""
        for name, tag in TAGE_OHNE_SOLL_TAG.items():
            self.assertEqual(melden(tag, heute_laufend(tag))["aufrufe"], [f"{tag} 20:01"], name)

    def test_urlaubs_und_krankheitskonfiguration_aendert_nichts(self):
        """Die Regel kennt keine Abwesenheit: Eine Uhr an einem Urlaubs- oder Kranktag erinnert wie sonst (die Zeit zählt trotzdem als gestempelt)."""
        tag = "2026-12-15"
        aus = melden(tag, heute_laufend(tag), {"urlaub_tage": [tag], "krank_tage": [tag]})
        self.assertEqual(aus["aufrufe"], [f"{tag} 20:01"])

    def test_mitternacht_und_jahreswechsel_ende_23_59(self):
        """Regelende 23:59 am 31.12.: erste Minute danach ist 00:00 am 01.01.2027 (Ortszeit), nicht der alte Tag."""
        aus = melden("2026-12-31", heute_laufend("2026-12-31", start_text="22:00"), {"regelzeit": [360, 1439]})
        self.assertEqual(aus["aufrufe"], ["2027-01-01 00:00"])

    def test_uhr_von_gestern_nach_mitternacht_loescht(self):
        """Läuft die Uhr um 00:30 noch vom Vortag, meldet die Seite 0 (Alarm und Benachrichtigung weg): dafür fragt die App beim Öffnen."""
        self.assertEqual(melden("2027-01-01", heute_laufend("2026-12-31"))["aufrufe"], [0])

    def test_minute_vor_dem_ende_und_null_minuten(self):
        """Kommen genau eine Minute vor dem Ende erinnert, Kommen um das Ende (0 Minuten Regelzeit übrig) nicht."""
        self.assertEqual(melden("2026-12-01", heute_laufend("2026-12-01", start_text="19:59", sekunden=0))["aufrufe"], ["2026-12-01 20:01"])
        self.assertEqual(melden("2026-12-01", heute_laufend("2026-12-01", start_text="20:00", sekunden=0))["aufrufe"], [0])


class LaufendeUhrGestellt(unittest.TestCase):
    """Der Rechenkern der laufenden Uhr (Widget, Meldung und App lesen denselben Stand) bei Mitternacht, Jahreswechsel und zurückgestellter Uhr."""

    def setUp(self):
        """Neue Datenbank in einem Wegwerf-Ordner (nie die echte)."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, ignore_errors=True)
        self.db = Db(os.path.join(self.ordner, "zeiterfassung.db"))

    def test_jahreswechsel_status_bleibt_beim_beginn(self):
        """Kommen 31.12.2026 23:50, Blick 01.01.2027 00:10: läuft, Beginn und Datum des alten Tages, 1200 Sekunden, nichts doppelt."""
        stempel.start(self.db, "ho", datetime(2026, 12, 31, 23, 50))
        s = stempel.status(self.db, datetime(2027, 1, 1, 0, 10))
        self.assertEqual((s["laeuft"], s["start_datum"], s["start_text"], s["sekunden"]), (True, "2026-12-31", "23:50", 1200))

    def test_zweites_kommen_waehrend_die_uhr_laeuft_wird_abgelehnt(self):
        """Doppeltes Tippen oder Widget plus App: ein zweites Kommen ändert den Beginn nicht und bucht nichts."""
        stempel.start(self.db, "ho", datetime(2026, 12, 31, 23, 50))
        with self.assertRaises(stempel.StempelFehler):
            stempel.start(self.db, "dst", datetime(2027, 1, 1, 0, 5))
        self.assertEqual(self.db.stempel_lesen()["start"], datetime(2026, 12, 31, 23, 50))
        self.assertEqual(self.db.tage_alle(), [])

    def test_uhr_zurueckgestellt_zaehlt_nie_negativ(self):
        """Wird die Uhr des Geräts nach dem Kommen zurückgestellt, sind es 0 Sekunden (nie negativ, kein Absturz); die Uhr läuft weiter."""
        stempel.start(self.db, "ho", datetime(2026, 12, 27, 12, 0))
        s = stempel.status(self.db, datetime(2026, 12, 27, 11, 40))
        self.assertEqual((s["laeuft"], s["sekunden"]), (True, 0))

    def test_gehen_bei_zurueckgestellter_uhr_bucht_keine_negative_zeit(self):
        """Gehen weit vor dem Beginn (mehr als die Toleranz) wird abgelehnt, die Uhr läuft danach weiter und der Tag bleibt leer."""
        stempel.start(self.db, "ho", datetime(2026, 12, 27, 12, 0))
        try:
            stempel.stop(self.db, datetime(2026, 12, 27, 11, 0))
        except stempel.StempelFehler:
            pass
        self.assertTrue(self.db.stempel_lesen())
        self.assertTrue(all((t.ho + t.dst) >= 0 for t in self.db.tage_alle()))

    def test_gehen_nach_mitternacht_bucht_auf_den_starttag_genau_einmal(self):
        """Kommen 31.12. 23:00, Gehen 01.01. 00:30 mit der Regel „über Mitternacht“ (ohne Regelzeit): eine Buchung von 90 Minuten, die Uhr ist aus."""
        konfig.setzen({konfig.MITTERNACHT_REGEL: True, "regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)
        stempel.start(self.db, "ho", datetime(2026, 12, 31, 23, 0))
        stempel.stop(self.db, datetime(2027, 1, 1, 0, 30))
        self.assertFalse(self.db.stempel_lesen())
        self.assertEqual([(t.datum.isoformat(), t.ho) for t in self.db.tage_alle()], [("2026-12-31", 90)])


class RahmenDerBehebung(unittest.TestCase):
    """Rahmen, den jede Änderung an der Erinnerung einhalten muss: keine neuen Rechte, jeder Wecker wird mit der Erinnerung gelöscht, kein Dauer-Wecken."""

    def setUp(self):
        """Liest Manifest und die Java-Dateien ohne Kommentare."""
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.erinnerung = _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.widget = _ohne_kommentare(_lesen(*JAVA, "Widget.java"))
        self.alle = {n: _ohne_kommentare(_lesen(*JAVA, n)) for n in os.listdir(os.path.join(HAUPT, "java", "de", "zeiterfassung", "app")) if n.endswith(".java")}

    def test_rechte_nur_die_bekannten(self):
        """Keine neuen Rechte im Manifest (genaue Alarme nur mit SCHEDULE_EXACT_ALARM, Entscheidung des Entwicklers 27.12.2026; kein Wake-Lock, keine Ausnahme von der Akku-Optimierung)."""
        rechte = set(re.findall(r'<uses-permission android:name="android\.permission\.([A-Z_]+)"', self.manifest))
        self.assertEqual(rechte, ERLAUBTE_RECHTE)
        for verboten in VERBOTENE_RECHTE:
            self.assertNotIn(verboten, self.manifest)

    def test_jeder_gesetzte_wecker_wird_beim_loeschen_abgesagt(self):
        """Alle Kennungen, die wecken() stellt, sagt planen(0) ab: ein Zwischen-Alarm darf nach „Gehen“ nicht übrig bleiben (sonst Meldung ohne Uhr)."""
        gestellt = set(re.findall(r"alarm\(c,\s*(\w+)\)", _rumpf(self.erinnerung, "private static void wecken(")))
        abgesagt = set(re.findall(r"a\.cancel\(alarm\(c,\s*(\w+)\)\)", _rumpf(self.erinnerung, "static synchronized void planen(")))
        self.assertTrue(gestellt)
        self.assertEqual(gestellt, abgesagt)

    def test_nur_ein_einziger_aufrufer_stellt_wecker(self):
        """Wecker werden nur in wecken() gestellt, und wecken() nur von planen und neuPlanen: Aufwachvorgänge je Erinnerung bleiben begrenzt."""
        ohne_wecken = self.erinnerung.replace(_rumpf(self.erinnerung, "private static void wecken("), "")
        self.assertNotRegex(ohne_wecken, r"\ba\.set\w*\(")
        aufrufer = {m for m in re.findall(r"static[^\n]*?(\w+)\([^)]*\)\s*\{(?:(?!\n    \}).)*?\bwecken\(", self.erinnerung, flags=re.S)}
        self.assertLessEqual(aufrufer, {"planen", "neuPlanen"})

    def test_kein_wecker_wiederholt_und_weckt_das_geraet(self):
        """Nirgends setRepeating mit Wecken (RTC_WAKEUP/ELAPSED_REALTIME_WAKEUP): der Minutentakt des Widgets ist ohne Wecken, die Erinnerung einmalig."""
        for name, text in self.alle.items():
            for aufruf in re.findall(r"setRepeating\([^;]*;|setInexactRepeating\([^;]*;", text):
                self.assertNotIn("WAKEUP", aufruf, f"{name}: {aufruf}")
        self.assertNotIn("Repeating", self.erinnerung)

    def test_widget_takt_nur_mit_laufender_uhr_und_widget(self):
        """Minutentakt des Widgets nur, wenn eine Uhr läuft und ein Widget auf dem Startbildschirm liegt; sonst abgesagt (Leerlauf ohne Aufwachvorgänge)."""
        self.assertRegex(_rumpf(self.widget, "static void zeichnen(Context c) {"), r"grenze\(c,\s*beginn,\s*laeuft\s*&&\s*ids\.length\s*>\s*0\)")
        self.assertRegex(_rumpf(self.widget, "public void onDisabled("), r"grenze\(c,\s*0,\s*false\)")
        self.assertIn("updatePeriodMillis=\"0\"", _lesen(HAUPT, "res", "xml", "widget.xml"))

    def test_zeitgeber_der_huelle_nur_in_den_bekannten_dateien(self):
        """Keine Handler-/Timer-/JobScheduler-Schleifen im Hintergrund außer den bekannten: kein zusätzlicher Dauerlauf nach der Behebung."""
        for name, text in self.alle.items():
            for verboten in ("JobScheduler", "WorkManager", "WakeLock", "new Timer(", "startForeground", "AlarmClock"):
                self.assertNotIn(verboten, text, f"{name}: {verboten}")

    def test_netz_nur_in_den_bekannten_dateien(self):
        """HttpURLConnection nur in MainActivity (lokaler Dienst), Wolke und Update (Update-Quelle der Hülle); die Erinnerung und das Widget gehen nie selbst ins Netz."""
        mit_netz = {n for n, t in self.alle.items() if re.search(r"HttpURLConnection|openConnection|new Socket\(", t)}
        self.assertLessEqual(mit_netz, {"MainActivity.java", "Wolke.java", "Update.java"})
        self.assertNotIn("Erinnerung.java", mit_netz)
        self.assertNotIn("Widget.java", mit_netz)

    def test_neustart_und_update_planen_neu_nur_wenn_noetig(self):
        """Nach Neustart oder neuer Version: nur ein noch nicht gezeigter Zeitpunkt bei laufender Uhr und von heute oder später; gezeigt wird nie doppelt."""
        rumpf = _rumpf(self.erinnerung, "static void neuPlanen(Context c) {")
        for bedingung in ("z > 0", "gezeigt(c) != z", "Widget.beginn(c) > 0", "heuteOderSpaeter(z)"):
            self.assertIn(bedingung, rumpf)
        self.assertIn("gezeigt(c) == geplanterZeitpunkt(c)", _rumpf(self.erinnerung, "private static synchronized void zeigen("))

    def test_wegwerf_schluessel_nicht_im_quelltext(self):
        """Kein Schlüsselspeicher und kein Passwort der Prüfpakete im Quelltext der Hülle (Wegwerf-Schlüssel gehören nur in den Bau am Emulator)."""
        for name, text in self.alle.items():
            self.assertNotRegex(text, r"storePassword|keyPassword|BEGIN (?:RSA |EC )?PRIVATE KEY", name)


class HilfeNenntVerspaetung(unittest.TestCase):
    """Sichtbares Verhalten gehört in die Hilfe, nicht nur in die README der Hülle."""

    def test_hilfe_nennt_spaetere_meldung_bei_ruhendem_handy(self):
        """Hilfe „Gehen vergessen“ (Android): ohne die Erlaubnis für genaue Alarme kann die Meldung im Tiefschlaf etwa 1 Stunde später kommen (am Emulator 61 Minuten)."""
        js = webtext.lesen("seiten/hilfe.js")
        a = js.index("gehen_meldung: {titel")
        zeile = js[a:js.index("\n", a)]
        self.assertIn("Ohne die Erlaubnis kommt sie später, bis zu etwa einer Stunde", zeile)


class UhrZeitenGleich(unittest.TestCase):
    """Beginn der laufenden Uhr in Widget, Meldung und App: dieselbe Quelle, dieselbe Minute."""

    def setUp(self):
        """Liest Widget.java, Uhrmeldung.java und die Seite."""
        self.widget = _ohne_kommentare(_lesen(*JAVA, "Widget.java"))
        self.meldung = _ohne_kommentare(_lesen(*JAVA, "Uhrmeldung.java"))

    def test_meldung_und_widget_lesen_denselben_beginn(self):
        """Die Meldung zählt ab Widget.beginn (setWhen), das Widget zeigt dieselbe Zahl: keine zweite Quelle, die nach Zeitzonenwechsel abweicht (ms seit 1970)."""
        self.assertIn(".setWhen(beginn)", self.meldung)
        self.assertIn("long beginn = Widget.beginn(c);", self.meldung)
        self.assertIn("seit(c, beginn)", self.meldung)
        self.assertNotRegex(self.widget + self.meldung, r"TimeZone\.setDefault|getOffset")

    def test_beginn_auf_ganze_minute_wie_der_dienst(self):
        """Der Dienst bucht ohne Sekunden; das Widget rundet den gemeldeten Beginn auf die Minute, damit Anzeige und Buchung gleich sind."""
        self.assertIn("Math.round(beginn / (double) MINUTE_MS) * MINUTE_MS", _rumpf(self.widget, "static void uhrSetzen("))


class AlarmKontingent(unittest.TestCase):
    """Nur die Erinnerung nutzt Alarme „auch im Ruhezustand“; der Minutentakt des Widgets teilt ihr Kontingent nicht."""

    def test_widget_hat_keinen_minutentakt_mehr(self):
        """Durchgang 11: Die Dauer zählt der Startbildschirm (TextClock); der einzige Alarm des Widgets ist ein einmaliger, ungenauer RTC-Alarm ohne Wecken
        und ohne „AndAllowWhileIdle“ bei 24 Stunden (Wechsel zum Chronometer)."""
        widget = _ohne_kommentare(_lesen(*JAVA, "Widget.java"))
        grenze = _rumpf(widget, "private static void grenze(Context c, long beginn, boolean an)")
        self.assertIn("a.set(AlarmManager.RTC,", grenze)
        self.assertNotIn("Repeating", widget)
        self.assertNotIn("AndAllowWhileIdle", widget)
        self.assertNotIn("RTC_WAKEUP", grenze)
        self.assertEqual(len(re.findall(r"\ba\.set\w*\(", widget)), 1)

    def test_nur_die_erinnerung_nutzt_den_ruhe_alarm(self):
        """Im ganzen Hülle-Code steht setAndAllowWhileIdle genau einmal: der Alarm RUHE der Erinnerung."""
        stellen = {name: len(re.findall(r"setAndAllowWhileIdle\(", _ohne_kommentare(_lesen(*JAVA, name)))) for name in sorted(os.listdir(os.path.join(*JAVA))) if name.endswith(".java")}
        self.assertEqual({n: z for n, z in stellen.items() if z}, {"Erinnerung.java": 1})


if __name__ == "__main__":
    unittest.main()
