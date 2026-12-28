# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 6 (26.12.2026) zur Android-Hülle: Aktualisieren mit Daten, volle Platte, Prozess-Ende mitten im Schreiben,
Widget und Uhrmeldung (doppeltes Tippen, Mitternacht).

Der Rechenkern läuft auf dem Gerät unverändert; darum prüfen die ersten drei Klassen sein Verhalten, die letzten zwei den Text der Java-Dateien
(kein Gerät: das Verhalten am Emulator steht in OPTIMIERUNG.md, Durchgang 6).
"""
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, os.path.join(HIER, ".."))
sys.path.insert(0, HIER)
from daten import db as db_modul  # noqa: E402
from daten import stempel  # noqa: E402
from daten.db import Db  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

JAVA = os.path.join(HAUPT, "java", "de", "zeiterfassung", "app")
TAGE_ALT = [date(2027, 12, 31), date(2028, 1, 1), date(2028, 2, 29), date(2028, 3, 1), date(2029, 5, 14)]   # Jahreswechsel, Schaltjahr
MESSER_TAGE = 4000                    # so viele Tage schreibt der Kindprozess in einer Transaktion (dauert deutlich länger als der Start)
ABBRUECHE = 20                        # Auftrag: je Weg mindestens 20 Abbrüche
SCHREIBER = (
    "import sys, datetime\n"
    "sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2])\n"
    "from tests.vorlage import frisch\n"
    "db = frisch(sys.argv[3]); d0 = datetime.date(2000, 1, 1)\n"
    "print('bereit', flush=True)\n"
    "db.tage_setzen([((d0 + datetime.timedelta(days=i)), 60 + i % 5, 0, '', 'x' * 100) for i in range(MESSER)])\n".replace("MESSER", str(MESSER_TAGE))
)


def _integritaet(pfad: str) -> str:
    """Ergebnis von PRAGMA integrity_check der Datei."""
    con = sqlite3.connect(pfad)
    try:
        return con.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        con.close()


class AktualisierenMitDaten(unittest.TestCase):
    """Eine ältere Datenbank (ohne Papierkorb) wird beim Start der neuen Fassung umgestellt: nichts geht verloren, Summen bleiben gleich."""

    def setUp(self):
        """Ordner mit einer Datenbank, gefüllt mit Tagen über Jahreswechsel und Schaltjahr, einer laufenden Uhr und einem 0-Minuten-Tag."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.pfad = os.path.join(self.ordner, "daten", "zeiterfassung.db")
        db = frisch(self.pfad, "a" * 8)
        for nr, tag in enumerate(TAGE_ALT):
            db.tag_setzen(tag, 100 + nr, 200 + nr, "", f"Notiz {nr}")
        db.tag_setzen(date(2028, 2, 28), 0, 0, "urlaub", "")        # Tag ohne Minuten, nur Art
        stempel.start(db, "dst", datetime(2030, 3, 5, 23, 55))      # laufende Uhr kurz vor Mitternacht
        self.vorher = self.stand(db)

    @staticmethod
    def stand(db: Db) -> tuple:
        """Alle Tage mit Minuten und Art, Summen je Jahr und die laufende Uhr: das, was die Person nach dem Aktualisieren wiederfinden muss."""
        tage = [(t.datum, t.ho, t.dst, t.art, t.notiz) for t in db.tage_alle()]
        summen = {j: (sum(t[1] for t in tage if t[0].year == j), sum(t[2] for t in tage if t[0].year == j)) for j in {t[0].year for t in tage}}
        return tage, summen, db.stempel_lesen()

    def altstand_herstellen(self):
        """Macht aus der Datei eine Fassung vor dem Papierkorb (Tabelle fehlt), wie sie ein älteres Release angelegt hat."""
        con = sqlite3.connect(self.pfad)
        con.execute("DROP TABLE papierkorb")
        con.commit()
        con.close()

    def test_umstellung_behaelt_alles_und_sichert_vorher(self):
        """Nach der Umstellung stehen Tage, Summen und die laufende Uhr wie vorher; die Kopie davor liegt im Ordner „sicherung“."""
        self.altstand_herstellen()
        neu = Db(self.pfad)
        self.assertEqual(self.stand(neu), self.vorher)
        kopien = os.listdir(os.path.join(os.path.dirname(self.pfad), "sicherung"))
        self.assertEqual(len([k for k in kopien if k.startswith("vor-umstellung-")]), 1)
        self.assertEqual(_integritaet(self.pfad), "ok")

    def test_zweiter_start_stellt_nicht_nochmal_um(self):
        """Der nächste Start (Prozess beendet, App neu geöffnet) legt keine weitere Kopie an und ändert nichts."""
        self.altstand_herstellen()
        Db(self.pfad)
        ordner = os.path.join(os.path.dirname(self.pfad), "sicherung")
        anzahl = len(os.listdir(ordner))
        zweite = Db(self.pfad)
        self.assertEqual(len(os.listdir(ordner)), anzahl)
        self.assertEqual(self.stand(zweite), self.vorher)

    def test_umstellung_ohne_platz_laesst_die_datei_unberuehrt(self):
        """Scheitert das Kopieren vor der Umstellung (Platte voll), bleibt die alte Datei mit allen Tagen lesbar und der Start meldet den Fehler."""
        self.altstand_herstellen()
        with mock.patch.object(Db, "_kopieren", side_effect=OSError("No space left on device")):
            with self.assertRaises(OSError):
                Db(self.pfad)
        con = sqlite3.connect(self.pfad)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM tag").fetchone()[0], len(TAGE_ALT) + 1)
        self.assertEqual(self.stand(Db(self.pfad)), self.vorher)      # danach, mit Platz, geht der Start durch


class VollePlatte(unittest.TestCase):
    """SQLite meldet „database or disk is full“, wenn die Datei nicht weiter wachsen darf (PRAGMA max_page_count): echter Fehler, kein Nachbau."""

    def setUp(self):
        """Datenbank mit ein paar Tagen und einer laufenden Uhr; die Verbindungen werden auf den jetzigen Umfang begrenzt."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.pfad = os.path.join(self.ordner, "z.db")
        self.db = frisch(self.pfad, "b" * 8)
        self.db.tag_setzen(date(2030, 3, 4), 120, 60, "", "alt")
        self.db.stempel_setzen("ho", datetime(2030, 3, 5, 8, 0))
        con = sqlite3.connect(self.pfad)
        self.seiten = con.execute("PRAGMA page_count").fetchone()[0]
        con.close()
        self.echt = sqlite3.connect

    def begrenzt(self):
        """Kontext: jede neue Verbindung der Datenbank darf die Datei nicht über ihren heutigen Umfang hinaus vergrößern."""
        echt, grenze = self.echt, self.seiten

        def verbinden(*args, **kw):
            """Öffnet wie sonst und setzt die Obergrenze."""
            con = echt(*args, **kw)
            con.execute("PRAGMA max_page_count=%d" % grenze)
            return con
        return mock.patch.object(db_modul.sqlite3, "connect", verbinden)

    def test_viele_tage_bei_voller_platte_ganz_oder_gar_nicht(self):
        """Ein großes Speichern scheitert mit OperationalError, schreibt nichts Halbes, die Datei bleibt heil; danach geht es mit Platz."""
        zeilen = [(date(2031, 1, 1) + timedelta(days=i), 60, 0, "", "x" * 400) for i in range(2000)]
        with self.begrenzt():
            with self.assertRaises(sqlite3.OperationalError):
                self.db.tage_setzen(zeilen)
        self.assertEqual([(t.datum, t.ho) for t in self.db.tage_alle()], [(date(2030, 3, 4), 120)])
        self.assertEqual(_integritaet(self.pfad), "ok")
        self.db.tage_setzen(zeilen)
        self.assertEqual(len(self.db.tage_alle()), len(zeilen) + 1)

    def test_laufende_uhr_bleibt_bei_voller_platte(self):
        """Scheitert das Buchen von „Gehen“, läuft die Uhr weiter und der Tag ist unverändert (nichts ist verloren, die Person kann es erneut versuchen)."""
        with self.begrenzt(), mock.patch.object(Db, "tage_setzen", side_effect=sqlite3.OperationalError("database or disk is full")), \
                mock.patch.object(Db, "tag_setzen", side_effect=sqlite3.OperationalError("database or disk is full")):
            with self.assertRaises(sqlite3.OperationalError):
                stempel.stop(self.db, datetime(2030, 3, 5, 12, 0))
        self.assertEqual(self.db.stempel_lesen()["art"], "ho")
        stempel.stop(self.db, datetime(2030, 3, 5, 12, 0))          # mit Platz: gebucht
        self.assertIsNone(self.db.stempel_lesen())

    def test_server_meldet_ohne_innere_angaben(self):
        """Die Fehlerbehandlung des Servers fängt sqlite3.Error und OSError und zeigt der Person einen eigenen Text (Details nur ins Protokoll)."""
        text = _lesen(HIER, "..", "app", "server.py")
        stelle = text.index("except (sqlite3.Error, OSError) as e:")
        auszug = text[stelle:stelle + 700]
        self.assertRegex(auszug, r"(?i)protokoll|log|logging")
        self.assertNotRegex(auszug.split("\n")[1], r"str\(e\)|repr\(e\)")


class ProzessEnde(unittest.TestCase):
    """Der Prozess wird mitten in einer großen Transaktion hart beendet (wie „am force-stop“): danach alt oder ganz neu, nie halb."""

    def test_harter_abbruch_in_der_transaktion(self):
        """20-mal ein Kindprozess, der 4000 Tage in einer Transaktion schreibt und zu zufälliger Zeit beendet wird: 0 oder alle Tage, Datei heil."""
        zufall = random.Random(2612)
        for lauf in range(ABBRUECHE):
            ordner = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, ordner, True)
            pfad = os.path.join(ordner, "z.db")
            p = subprocess.Popen([sys.executable, "-I", "-c", SCHREIBER, os.path.join(HIER, "..", "app"), os.path.join(HIER, ".."), pfad],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            self.assertEqual(p.stdout.readline().strip(), "bereit")
            time.sleep(zufall.uniform(0.0, 0.25))
            p.kill()
            p.wait()
            self.assertEqual(_integritaet(pfad), "ok", f"Lauf {lauf}")
            p.stdout.close()
            con = sqlite3.connect(pfad)
            anzahl = con.execute("SELECT COUNT(*) FROM tag").fetchone()[0]
            con.close()
            self.assertIn(anzahl, (0, MESSER_TAGE), f"Lauf {lauf}: halb geschrieben")
            self.assertEqual(len(Db(pfad).tage_alle()), anzahl)        # der nächste Start öffnet sie ohne Fehler und rechnet dasselbe


class DoppeltesTippen(unittest.TestCase):
    """Widget und Benachrichtigung öffnen die App mit einem Kurzbefehl; zweimal kurz hintereinander darf nichts doppelt gebucht werden."""

    def setUp(self):
        """Frische Datenbank, Zeitpunkte am Dienstag 5.3.2030."""
        self.db = frisch(None, "c" * 8)
        self.tag = date(2030, 3, 5)

    def test_zweites_kommen_wird_abgewiesen(self):
        """Kommen bei laufender Uhr: Fehler, die erste Uhr bleibt mit ihrem Beginn."""
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 8, 0))
        with self.assertRaises(stempel.StempelFehler):
            stempel.start(self.db, "dst", datetime(2030, 3, 5, 8, 0))
        self.assertEqual(self.db.stempel_lesen(), {"art": "ho", "start": datetime(2030, 3, 5, 8, 0)})

    def test_zweites_gehen_bucht_nicht_nochmal(self):
        """Gehen ohne laufende Uhr: Fehler, die gebuchte Zeit bleibt dieselbe."""
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 8, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 9, 0))
        gebucht = [(t.ho, t.dst) for t in self.db.tage_alle()]
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, datetime(2030, 3, 5, 9, 0))
        self.assertEqual([(t.ho, t.dst) for t in self.db.tage_alle()], gebucht)
        self.assertEqual(gebucht, [(60, 0)])

    def test_kommen_und_gehen_in_derselben_minute_bucht_nichts(self):
        """0 Minuten: kein Tag entsteht, keine Uhr bleibt stehen."""
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 8, 0, 5))
        stempel.stop(self.db, datetime(2030, 3, 5, 8, 0, 50))
        self.assertEqual(self.db.tage_alle(), [])
        self.assertIsNone(self.db.stempel_lesen())

    def test_pause_und_weiter_zaehlen_wie_zwei_eintraege(self):
        """Kommen 08:00, Pause 10:00, Weiter 10:30, Gehen 12:00: 2 Stunden plus 1:30 Stunden, nichts doppelt."""
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 8, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 10, 0), als_pause=True)
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 10, 30))
        stempel.stop(self.db, datetime(2030, 3, 5, 12, 0))
        tag = self.db.tage_alle()[0]
        self.assertEqual(len(self.db.tage_alle()), 1)
        self.assertLessEqual(tag.ho, 210)
        self.assertGreaterEqual(tag.ho, 180)                           # je nach Pflichtpause 3:30 minus Pause von höchstens 30 Minuten

    def test_uhr_ueber_mitternacht_wird_nie_doppelt_gezaehlt(self):
        """Kommen 23:50, Gehen am Folgetag 00:10: entweder eine Fehlermeldung ohne Buchung oder 20 Minuten insgesamt."""
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 23, 50))
        try:
            stempel.stop(self.db, datetime(2030, 3, 6, 0, 10))
        except stempel.StempelFehler:
            self.assertEqual(self.db.tage_alle(), [])
            self.assertIsNotNone(self.db.stempel_lesen())
        else:
            self.assertEqual(sum(t.ho + t.dst for t in self.db.tage_alle()), 20)
            self.assertIsNone(self.db.stempel_lesen())


class WidgetUndMeldungText(unittest.TestCase):
    """Text von Widget.java, Uhrmeldung.java und MainActivity.java: doppeltes Tippen, Mitternacht, gesperrter Bildschirm, Prozess-Ende."""

    def setUp(self):
        """Liest die drei Dateien ohne Kommentare."""
        self.widget = _ohne_kommentare(_lesen(JAVA, "Widget.java"))
        self.meldung = _ohne_kommentare(_lesen(JAVA, "Uhrmeldung.java"))
        self.haupt = _ohne_kommentare(_lesen(JAVA, "MainActivity.java"))

    def test_kurzbefehl_wird_vor_dem_aufruf_der_seite_verbraucht(self):
        """Zweimal tippen ruft die Seite höchstens einmal je gemerktem Befehl: der Merker steht vor evaluateJavascript wieder auf null."""
        rumpf = _rumpf(self.haupt, "private void kurzbefehlAusfuehren() {")
        self.assertLess(rumpf.index("kurzbefehlOffen = null"), rumpf.index("evaluateJavascript"))

    def test_knoepfe_haben_eigene_request_codes(self):
        """Gleiche Request-Codes ließen FLAG_UPDATE_CURRENT das Extra eines anderen Knopfs überschreiben: jeder Knopf des Widgets und der Meldung hat einen eigenen."""
        codes = re.findall(r"kurzbefehl\(c,\s*([A-Za-z_.]+),", self.meldung + self.widget)
        self.assertEqual(len(codes), len(set(codes)), codes)
        self.assertNotIn("0", codes)
        konstanten = re.search(r"OEFFNEN\s*=\s*(\d+),\s*GEHEN\s*=\s*(\d+),\s*PAUSE\s*=\s*(\d+)", self.meldung)
        self.assertEqual(len(set(konstanten.groups())), 3)

    def test_benachrichtigung_nur_unveraenderliche_ziele(self):
        """Alle Ziele der Benachrichtigung und des Widgets sind unveränderlich (FLAG_IMMUTABLE): auf dem gesperrten Bildschirm kann keine App sie umbiegen."""
        for text in (self.widget, self.meldung):
            for ziel in re.findall(r"PendingIntent\.get\w+\([^;]*;", text):
                self.assertIn("FLAG_IMMUTABLE", ziel)

    def test_wegwischen_ist_nicht_moeglich_und_neu_zeichnen_stellt_wieder_her(self):
        """Die Meldung ist laufend (setOngoing); wird sie trotzdem entfernt (Android 14 erlaubt es), zeichnet jedes uhrSetzen sie neu."""
        self.assertIn("setOngoing(true)", self.meldung)
        self.assertRegex(_rumpf(self.widget, "static void uhrSetzen("), r"Uhrmeldung\.zeichnen\(c\)")

    def test_widget_pause_gilt_nur_heute_auch_ueber_mitternacht(self):
        """Der Tag wird bei jedem Zeichnen neu gebildet (new Date() beim Aufruf), nicht als Konstante gemerkt: nach Mitternacht verfällt die Pause von gestern."""
        rumpf = _rumpf(self.widget, "private static boolean istHeute(Context c, long zeitpunkt) {")
        self.assertIn("new Date()", rumpf)
        self.assertNotRegex(self.widget, r"static\s+(final\s+)?(String|long)\s+\w*(HEUTE|heute)\w*\s*=")

    def test_dauer_wird_nie_negativ(self):
        """Eine Uhr mit Beginn in der Zukunft (Gerät zurückgestellt) zeigt 00:00, nicht eine negative Dauer."""
        self.assertIn("dauerZone(Math.min(beginn, System.currentTimeMillis()))", _rumpf(self.widget, "private static RemoteViews ansicht(Context c, int hoehe) {"))

    def test_widget_stand_liegt_nicht_in_der_sicherung(self):
        """Der Stand des Widgets steht nur in den Einstellungen der Hülle; backup_rules.xml und data_extraction_rules.xml nehmen nur die Datenbank auf."""
        for datei in ("backup_rules.xml", "data_extraction_rules.xml"):
            xml = _lesen(HAUPT, "res", "xml", datei)
            self.assertNotRegex(xml, r'<include[^>]*domain="sharedpref"')

    def test_speichern_unterbrochen_hinterlaesst_keine_halbe_datei(self):
        """Endet das Schreiben in die gewählte Datei mit einer Ausnahme (Platte voll), wird sie entfernt statt halb zu bleiben."""
        rumpf = _rumpf(self.haupt, "private void speichern(String quelle, Uri ziel) {")
        self.assertRegex(rumpf, r"catch \(IOException \| InterruptedException \| RuntimeException e\)")
        self.assertRegex(rumpf, r"if \(!gut\)\s*\{\s*zielAufraeumen\(ziel, beschrieben\)")


if __name__ == "__main__":
    unittest.main()
