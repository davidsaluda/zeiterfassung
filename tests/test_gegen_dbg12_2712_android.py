# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehlersuche Android, Durchgang 12 (28.12.2026): Funde am Emulator (API 37), je mit einem Test, der vor der Behebung rot war.
(1) Ein Kurzbefehl (Knopf in Benachrichtigung oder Widget) bucht, während ein Blatt mit ungespeicherten Eingaben offen ist: stempelUebernehmen
schloss das Blatt ohne Rückfrage, die Eingaben waren weg.
(2) Ein Erfolg von „Jetzt synchronisieren“ beendete die Staffel der Automatik nicht (sync.nach_hand): Nach drei Fehlschlägen von Hand und einem Erfolg
blieb die Abfrage der Liste jede Minute aus, und der nächste Fehlschlag wartete den normalen Takt (10 Minuten) statt 1 Minute.
(3) Zurück (Taste, Wischgeste) ging nach der Rückfrage „Änderungen verwerfen?“ nicht noch einmal: WebView.goBack überspringt den Eintrag, den die Seite
im popstate ohne Tipp neu anlegt (Chromium schützt so vor Zurück-Fallen); die Hülle meldete trotzdem „kann zurück“ und schluckte die Taste. Der Schritt zurück
läuft jetzt als Skript (history.back()), das diese Regel nicht trifft; am Emulator mit CDP belegt (siehe OPTIMIERUNG.md).
Probe in echtem Chrome gegen einen Wegwerf-Dienst mit erfundenen Tagen."""
import os
import sys
import unittest
from datetime import datetime, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from daten import sync  # noqa: E402
from test_android_update_0812 import _java  # noqa: E402
from test_sicherheit_android import _rumpf  # noqa: E402
from test_gegen_dbg_2512_web import ALTER_TAG, MIT_BROWSER, MitSeite  # noqa: E402

BLATT_MIT_EINGABE = f"""tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
  const NOTIZ = "#blatt #e-notiz";"""
# Zustand nach dem Kurzbefehl: ob die Rückfrage steht, wie oft „Kommen“ gebucht wurde, welches Blatt offen ist und was in der Notiz steht.
ZUSTAND_LESEN = """const zustand = () => ({frage: !!document.querySelector("#frage-nein"), start: __stempel("start"), blatt: __offenesBlatt(),
    notiz: document.querySelector("#blatt #e-notiz")?.value ?? null});"""


@MIT_BROWSER
class KurzbefehlBeiOffenemBlatt(MitSeite):
    """„Kommen“ aus Widget oder Benachrichtigung verwirft nie ungefragt, was in einem offenen Blatt noch nicht gespeichert ist (Schließen verwirft nie ungefragt)."""

    def test_mit_eingabe_fragt_zuerst_und_bucht_noch_nicht(self):
        """Notiz im Tag-Blatt getippt, dann Kurzbefehl: Rückfrage steht, nichts ist gebucht, das Blatt darunter bleibt."""
        r = self.probe(BLATT_MIT_EINGABE + ZUSTAND_LESEN + """__tippen(NOTIZ, "Halbfertig"); kurzbefehl("kommen_ho"); await __pause(1200);
          return zustand();""")
        self.assertTrue(r["frage"], r)
        self.assertEqual(r["start"], 0, r)

    def test_nein_laesst_blatt_und_eingabe_unberuehrt(self):
        """„Weiter bearbeiten“: Es wird nichts gebucht, das Tag-Blatt ist wieder da, die Notiz steht noch darin."""
        r = self.probe(BLATT_MIT_EINGABE + ZUSTAND_LESEN + """__tippen(NOTIZ, "Halbfertig"); const k = kurzbefehl("kommen_ho"); await __pause(1200);
          if (document.querySelector("#frage-nein")) __klick("#frage-nein");
          await k; await __ruhig(); return zustand();""")
        self.assertEqual(r["start"], 0, r)
        self.assertNotEqual(r["blatt"], "", r)
        self.assertEqual(r["notiz"], "Halbfertig", r)

    def test_ja_bucht_und_schliesst_das_blatt(self):
        """Bestätigt die Person, wird gebucht wie sonst (das Blatt geht zu, genau ein Kommen)."""
        r = self.probe(BLATT_MIT_EINGABE + ZUSTAND_LESEN + """__tippen(NOTIZ, "Halbfertig"); const k = kurzbefehl("kommen_ho"); await __pause(1200);
          if (document.querySelector("#frage-ja")) __klick("#frage-ja");
          await k; await __ruhig(); return zustand();""")
        self.assertEqual(r["start"], 1, r)
        self.assertEqual(r["blatt"], "", r)

    def test_ohne_eingabe_wird_nicht_gefragt(self):
        """Ein offenes Blatt ohne Änderung wird nicht zur Frage: Der Kurzbefehl bucht gleich (nichts geht verloren)."""
        r = self.probe(BLATT_MIT_EINGABE + ZUSTAND_LESEN + """const k = kurzbefehl("kommen_ho"); await k; await __ruhig(); return zustand();""")
        self.assertFalse(r["frage"], r)
        self.assertEqual(r["start"], 1, r)


class StaffelNachErfolgVonHand(unittest.TestCase):
    """Nach Fehlschlägen unterwegs und einem Erfolg von Hand gilt die Automatik wieder als gesund (Liste jede Minute, danach 1 Minute Staffel)."""
    T0 = datetime(2026, 12, 28, 0, 30, 0)
    ERFOLG = {"sync_ziele": {"netz": {"ok": True, "wiederholen": False, "zeit": (T0 + timedelta(minutes=2)).isoformat(timespec="seconds")}}}

    def test_erfolg_von_hand_setzt_die_fehlversuche_zurueck(self):
        """Drei Fehlversuche, dann ein Erfolg von Hand nach dem letzten Blick der Automatik: keine Fehlversuche mehr, Zeit des Erfolgs."""
        zustand = sync.nach_hand((7, self.T0, 3), self.ERFOLG, "netz")
        self.assertEqual(zustand, (7, self.T0 + timedelta(minutes=2), 0))

    def test_nach_dem_erfolg_wartet_der_naechste_fehlschlag_nur_eine_minute(self):
        """Der Fehlschlag danach beginnt die Staffel neu: nach 1 Minute fällig (vorher 10 Minuten, weil der alte Zähler weiterlief)."""
        zustand = sync.nach_hand((7, self.T0, 3), self.ERFOLG, "netz")
        zustand = sync.unerreicht(zustand, 7, self.T0 + timedelta(minutes=3))
        self.assertEqual(zustand[2], 1)
        self.assertTrue(sync.faellig(zustand, 7, self.T0 + timedelta(minutes=4)))

    def test_erfolg_vor_dem_letzten_blick_aendert_nichts(self):
        """Ein Erfolg, der vor dem letzten Versuch der Automatik lag, ist überholt: Der Zustand bleibt."""
        self.assertEqual(sync.nach_hand((7, self.T0 + timedelta(minutes=5), 3), self.ERFOLG, "netz"), (7, self.T0 + timedelta(minutes=5), 3))

    def test_ohne_fehlversuche_bleibt_der_zustand(self):
        """Ohne Fehlversuche gibt es nichts zurückzusetzen (die Automatik behält ihre Zeit)."""
        self.assertEqual(sync.nach_hand((7, self.T0, 0), self.ERFOLG, "netz"), (7, self.T0, 0))
        self.assertEqual(sync.nach_hand((7, self.T0), self.ERFOLG, "netz"), (7, self.T0))


class ZurueckAlsSkript(unittest.TestCase):
    """Zurück geht über history.back() der Seite, nicht über WebView.goBack (das überspringt vom Skript ohne Tipp angelegte Einträge)."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare."""
        self.java = _java("MainActivity.java")

    def test_hilfsfunktion_ruft_history_back_per_skript(self):
        """Ein Schritt zurück ist ein Skript im WebView."""
        self.assertIn('evaluateJavascript("history.back()"', _rumpf(self.java, "private void seiteZurueck() {"))

    def test_taste_und_geste_nutzen_sie(self):
        """Beide Wege (OnBackInvokedCallback ab Android 13, onBackPressed bis Android 12) gehen darüber."""
        self.assertIn("seiteZurueck();", _rumpf(self.java, "private void zurueckAktualisieren() {"))
        self.assertIn("seiteZurueck();", _rumpf(self.java, "public void onBackPressed() {"))

    def test_kein_goback_mehr(self):
        """WebView.goBack kommt nirgends mehr vor."""
        self.assertNotIn("goBack()", self.java)


if __name__ == "__main__":
    unittest.main()
