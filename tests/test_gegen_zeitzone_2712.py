# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Zeitzone auf Reisen“ (Entscheidung des Entwicklers 27.12.2026), unabhängig vom Bauteam geschrieben, nur Tests, erfundene Zeiten, feste Zonen
ohne tzdata (feste Versätze, in der Zeitumstellung die erfundene deutsche Ortszeit). Regel: Eine laufende Uhr zeigt überall die Uhrzeit, mit der sie
gebucht wurde; gerechnet wird in echten Minuten, der Tag der Buchung ist der Tag des Beginns (in der Zone des Beginns).
(3) Uhr in Zone A gestartet, in Zone B beendet (Osten, Westen, über Mitternacht, mit Neustart, per Sync): keine Meldung „Ende liegt vor dem Beginn“ oder
„in der Zukunft“, Dauer in echten Minuten. (1) Der Dienst nennt der Seite seine Wanduhr mit Versatz (Name des Feldes offen: gesucht wird jeder Wert, der
den Versatz des Dienstes trägt); die zwei übersprungenen Klassen in test_gegen_dbg4_2612_web sind eingeschaltet. (2) Android: Meldung und „Soll um“
formatieren nicht mit der Zone des Geräts (Quelltextprüfung; am Gerät nicht prüfbar).
Elternzeit- und Teilzeit-Abschnitte berühren die Zeitzone nicht (Zählregeln unverändert, ein Test sichert die Tagesrechnung gegen die Zone ab).
Nur Wegwerf-Datenbanken, nie die echte Datenbank."""
import contextlib
import http.client
import json
import os
import re
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from tests.test_gegen_jahreswechsel_debug import MESZ, MEZ, deutsche_ortszeit  # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402
import webtext  # noqa: E402

BERLIN, NEW_YORK, TOKIO = timezone(timedelta(hours=1)), timezone(timedelta(hours=-5)), timezone(timedelta(hours=9))     # Dezember, ohne Sommerzeit
NEW_YORK_SOMMER = timezone(timedelta(hours=-4))
REGELN = {"regelzeit_an": False, "stempel_mitternacht": True}
MONTAG = (2026, 12, 7)                                                    # Montag, kein Feiertag
WURZEL = os.path.dirname(HIER)
_ORTSZEIT = {}


def ortszeit_von(zone):
    """Ersatz für stempel._ortszeit: dieselbe Wanduhr als Ortszeit der festen Zone (je Zone eine Funktion, damit die Zwischenspeicher je Zone getrennt bleiben)."""
    return _ORTSZEIT.setdefault(zone, lambda wand: wand.replace(tzinfo=zone, fold=0))


def im_ort_von(ortszeit):
    """Ersatz für stempel._im_ort zu einer Ersatz-Ortszeit: derselbe Zeitpunkt in der Ortszeit (sucht die Wanduhr, die ortszeit auf diesen Zeitpunkt abbildet)."""
    def im_ort(t):
        """Der Zeitpunkt t in der Ortszeit des Ersatzes."""
        welt = t.astimezone(timezone.utc).replace(tzinfo=None)
        for stunden in range(-14, 15):
            for fold in (0, 1):
                o = ortszeit((welt + timedelta(hours=stunden)).replace(fold=fold))
                if o == t:
                    return o
        raise AssertionError(f"Ersatz-Ortszeit kennt {t} nicht")
    return im_ort


def um(zone, jahr, monat, tag, stunde, minute) -> datetime:
    """Zeitpunkt zur Wanduhr stunde:minute am Tag in der Zone (mit Versatz)."""
    return datetime(jahr, monat, tag, stunde, minute, tzinfo=zone)


class Reise(unittest.TestCase):
    """Datenbank, Regeln und Zonenwechsel des Geräts (die Ortszeit des Rechenkerns wird je Block ersetzt)."""

    def setUp(self):
        """Frische Datenbank in einem Wegwerf-Ordner, Regeln: keine Regelarbeitszeit, Mitternacht erlaubt; danach wieder die Standardregeln."""
        self.pfad = os.path.join(tempfile.mkdtemp(), "t.db")
        self.db = frisch(self.pfad)
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen(REGELN)

    @contextlib.contextmanager
    def in_zone(self, zone):
        """Das Gerät steht in der Zone zone (Ersatz der Ortszeit des Rechenkerns, auch ein Ersatz wie deutsche_ortszeit ist erlaubt); beide Wege des Rechenkerns
        zur Ortszeit (_ortszeit: Wanduhr -> Zeitpunkt, _im_ort: Zeitpunkt -> Ortszeit) zeigen in dieselbe Zone."""
        ortszeit = zone if callable(zone) else ortszeit_von(zone)
        with mock.patch.object(stempel, "_ortszeit", ortszeit), mock.patch.object(stempel, "_im_ort", im_ort_von(ortszeit)):
            yield

    def reise(self, zone_a, von, zone_b, bis, art="ho", **stop) -> dict:
        """Kommen um von (Zeitpunkt in Zone A), Gehen ohne Uhrzeit um bis (Zeitpunkt in Zone B); Antwort von stop."""
        with self.in_zone(zone_a):
            stempel.start(self.db, art, von)
        with self.in_zone(zone_b):
            return stempel.stop(self.db, stempel.jetzt_der_uhr(self.db, bis), **stop)    # wie die Route (routen_zeiten): Wanduhr der Zone der Buchung

    def pruefen(self, r, minuten, tag, wand=None):
        """Gebucht sind minuten echte Minuten am Tag des Beginns (JJJJ-MM-TT), die Uhr ist beendet; mit wand (Kommen, Gehen als hh:mm) trägt der Tag
        die Uhrzeiten der Zone des Beginns (die Uhrzeit, mit der gebucht wurde, nicht die Wanduhr der Zone des Endes)."""
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"], r["laeuft"]), (minuten, tag, False))
        if wand:
            t = stempel._tag_von(self.db, datetime.fromisoformat(tag).date())
            self.assertEqual((stempel.fmt_hhmm(t.kommen), stempel.fmt_hhmm(t.gehen)), wand, "Kommen und Gehen des Tages")


class UhrInZoneAGestartetInZoneBBeendet(Reise):
    """Punkt (3): Dauer in echten Minuten, Tag des Beginns, keine Meldung über Ende vor Beginn oder Zukunft."""

    def test_nach_westen(self):
        """Berlin 09:00 (08:00 UTC), Gehen in New York 07:00 (12:00 UTC): 240 Minuten, Tag 07.12.; ein Vergleich der Wanduhren sähe das Ende vor dem Beginn."""
        self.pruefen(self.reise(BERLIN, um(BERLIN, *MONTAG, 9, 0), NEW_YORK, um(NEW_YORK, *MONTAG, 7, 0)), 240, "2026-12-07", ("09:00", "13:00"))

    def test_nach_osten(self):
        """New York 09:00 (14:00 UTC), Gehen in Berlin 18:00 (17:00 UTC): 180 Minuten; die Wanduhr des Endes ist Stunden nach dem Beginn, die echte Zeit nicht."""
        self.pruefen(self.reise(NEW_YORK, um(NEW_YORK, *MONTAG, 9, 0), BERLIN, um(BERLIN, *MONTAG, 18, 0)), 180, "2026-12-07", ("09:00", "12:00"))

    def test_nach_osten_ende_liegt_nicht_in_der_zukunft(self):
        """Tokio 09:00 (00:00 UTC), Gehen in Berlin 02:00 (01:00 UTC): Die Wanduhr in Berlin ist früher als die in Tokio, das Ende ist weder Zukunft noch vor dem Beginn: 60 Minuten."""
        self.pruefen(self.reise(TOKIO, um(TOKIO, *MONTAG, 9, 0), BERLIN, um(BERLIN, *MONTAG, 2, 0)), 60, "2026-12-07")

    def test_ueber_mitternacht_nach_westen(self):
        """Berlin 23:00 am 07.12. (22:00 UTC), Gehen in New York 18:30 am 07.12. (23:30 UTC; in Berlin schon 00:30 am 08.12.): 90 Minuten, Tag des Beginns 07.12."""
        self.pruefen(self.reise(BERLIN, um(BERLIN, *MONTAG, 23, 0), NEW_YORK, um(NEW_YORK, *MONTAG, 18, 30)), 90, "2026-12-07", ("23:00", "24:30"))

    def test_ueber_mitternacht_nach_osten(self):
        """New York 20:00 am 07.12. (01:00 UTC), Gehen in Berlin 04:00 am 08.12. (03:00 UTC): 120 Minuten, Tag 07.12. (am Ende ist es in New York erst 22:00)."""
        self.pruefen(self.reise(NEW_YORK, um(NEW_YORK, *MONTAG, 20, 0), BERLIN, um(BERLIN, 2026, 12, 8, 4, 0)), 120, "2026-12-07", ("20:00", "22:00"))

    def test_tag_des_endes_liegt_vor_dem_tag_des_beginns(self):
        """Tokio 01:00 am 08.12. (16:00 UTC am 07.12.), Gehen in Berlin 17:30 am 07.12. (16:30 UTC): Das Ende liegt einen Kalendertag vor dem Beginn, die Zeit trotzdem 30 Minuten; Tag 08.12."""
        self.pruefen(self.reise(TOKIO, um(TOKIO, 2026, 12, 8, 1, 0), BERLIN, um(BERLIN, *MONTAG, 17, 30)), 30, "2026-12-08", ("01:00", "01:30"))

    def test_null_minuten_in_zwei_zonen(self):
        """Derselbe Zeitpunkt (08:00 UTC) in Berlin begonnen und in New York beendet: nichts gebucht, keine Meldung."""
        r = self.reise(BERLIN, um(BERLIN, *MONTAG, 9, 0), NEW_YORK, um(NEW_YORK, *MONTAG, 3, 0))
        self.assertEqual((r["leer"], r["laeuft"], self.db.stempel_lesen()), (True, False, None))

    def test_jahreswechsel(self):
        """Tokio 08:00 am 01.01.2027 (23:00 UTC am 31.12.) bis New York 20:00 am 31.12.2026 (01:00 UTC): 120 Minuten, Tag 01.01.2027."""
        self.pruefen(self.reise(TOKIO, um(TOKIO, 2027, 1, 1, 8, 0), NEW_YORK, um(NEW_YORK, 2026, 12, 31, 20, 0)), 120, "2027-01-01", ("08:00", "10:00"))

    def test_schaltjahr_ueber_mitternacht(self):
        """Berlin 23:30 am 28.02.2028 (22:30 UTC) bis New York 18:30 am 28.02. (23:30 UTC; in Berlin der 29.02., 00:30): 60 Minuten, Tag 28.02.2028."""
        self.pruefen(self.reise(BERLIN, um(BERLIN, 2028, 2, 28, 23, 30), NEW_YORK, um(NEW_YORK, 2028, 2, 28, 18, 30)), 60, "2028-02-28")

    def test_schalttag_selbst(self):
        """Berlin 10:00 am 29.02.2028 bis Tokio 20:00 desselben Tages (11:00 UTC; Berlin 10:00 = 09:00 UTC): 120 Minuten, Tag 29.02.2028."""
        self.pruefen(self.reise(BERLIN, um(BERLIN, 2028, 2, 29, 10, 0), TOKIO, um(TOKIO, 2028, 2, 29, 20, 0)), 120, "2028-02-29")

    def test_feiertag(self):
        """1. Weihnachtstag 25.12.2026 (Feiertag): Berlin 09:00 bis New York 05:00 (11:00 Berlin) bucht 120 Minuten wie an jedem Tag, die Zone ändert daran nichts."""
        r = self.reise(BERLIN, um(BERLIN, 2026, 12, 25, 9, 0), NEW_YORK, um(NEW_YORK, 2026, 12, 25, 5, 0))
        self.pruefen(r, 120, "2026-12-25")

    def test_zeitumstellung_berlin_nach_new_york(self):
        """Umstellungstag 25.10.2026 (25 Stunden): Berlin 02:30 MESZ (00:30 UTC) bis New York 00:00 (Sommerzeit −4, 04:00 UTC) am selben Tag: 210 echte Minuten."""
        r = self.reise(deutsche_ortszeit, datetime(2026, 10, 25, 2, 30, tzinfo=MESZ), ortszeit_von(NEW_YORK_SOMMER), um(NEW_YORK_SOMMER, 2026, 10, 25, 0, 0))
        self.pruefen(r, 210, "2026-10-25")

    def test_zeitumstellung_new_york_nach_berlin(self):
        """Umstellungstag 25.10.2026: New York 20:00 am 24.10. (Sommerzeit −4, 00:00 UTC am 25.10.) bis Berlin 03:30 MEZ (02:30 UTC): 150 echte Minuten, Tag 24.10."""
        r = self.reise(NEW_YORK_SOMMER, um(NEW_YORK_SOMMER, 2026, 10, 24, 20, 0), deutsche_ortszeit, datetime(2026, 10, 25, 3, 30, tzinfo=MEZ))
        self.pruefen(r, 150, "2026-10-24")

    def test_tagesrechnung_haengt_nicht_von_der_zone_des_endes_ab(self):
        """Derselbe Zeitraum (08:00 bis 12:00 UTC am Montag, in Berlin begonnen) ergibt in Berlin, New York und Tokio beendet dieselbe Buchung (Tageszeiten, Pause)."""
        ergebnisse = []
        for nr, zone_b in enumerate((BERLIN, NEW_YORK, TOKIO)):
            self.setUp()
            ende = um(timezone.utc, *MONTAG, 12, 0).astimezone(zone_b)
            r = self.reise(BERLIN, um(BERLIN, *MONTAG, 9, 0), zone_b, ende)
            tag = stempel._tag_von(self.db, datetime(*MONTAG).date())
            ergebnisse.append((r["gebucht_min"], r["pause_min"], r["gebucht_datum"], tag.kommen, tag.gehen))
        self.assertEqual(len(set(ergebnisse)), 1, ergebnisse)

    def test_mit_neustart_der_app_dazwischen(self):
        """Uhr in Berlin gestartet, App beendet, Gerät in New York, App neu gestartet (neue Verbindung auf dieselbe Datei): Status zeigt 09:00 und echte 4 Stunden, Gehen bucht 240."""
        with self.in_zone(BERLIN):
            stempel.start(self.db, "ho", um(BERLIN, *MONTAG, 9, 0))
        self.db = frisch(self.pfad)
        with self.in_zone(NEW_YORK):
            s = stempel.status(self.db, um(NEW_YORK, *MONTAG, 7, 0))
            self.assertEqual((s["laeuft"], s["start_text"], s["sekunden"]), (True, "09:00", 4 * 3600), s)
            self.pruefen(stempel.stop(self.db, um(NEW_YORK, *MONTAG, 7, 0)), 240, "2026-12-07")

    def test_status_zeigt_die_uhrzeit_der_buchung_in_jeder_zone(self):
        """„Läuft seit“: Beginn 09:00 (Berlin) heißt 09:00 in Berlin, New York und Tokio, die Sekunden sind die echten."""
        with self.in_zone(BERLIN):
            stempel.start(self.db, "dst", um(BERLIN, *MONTAG, 9, 0))
        for zone, jetzt, sek in ((BERLIN, um(BERLIN, *MONTAG, 9, 30), 1800), (NEW_YORK, um(NEW_YORK, *MONTAG, 3, 30), 1800),
                                 (TOKIO, um(TOKIO, *MONTAG, 17, 30), 1800)):
            with self.subTest(zone=zone), self.in_zone(zone):
                s = stempel.status(self.db, jetzt)
                self.assertEqual((s["start_text"], s["start_datum"], s["sekunden"]), ("09:00", "2026-12-07", sek), s)

    def test_pause_und_weiter_ueber_die_zone(self):
        """Pause („Gehen“ mit als_pause) in New York nach dem Kommen in Berlin merkt die Pause mit der echten Zeit; Weiter in Tokio und Gehen buchen beide Stücke in echten Minuten."""
        self.reise(BERLIN, um(BERLIN, *MONTAG, 9, 0), NEW_YORK, um(NEW_YORK, *MONTAG, 5, 0), als_pause=True)                   # 09:00 bis 11:00 Berlin = 120
        with self.in_zone(TOKIO):
            stempel.start(self.db, "ho", um(TOKIO, *MONTAG, 20, 0))                                                           # 12:00 Berlin (11:00 UTC)
            r = stempel.stop(self.db, um(TOKIO, *MONTAG, 21, 0))                                                              # 13:00 Berlin
        self.assertEqual(r["gebucht_min"], 60, r)


class LaufendeUhrVomAnderenGeraet(Reise):
    """Punkt (3), Sync: Die Uhr kommt als Satz (Beginn mit Versatz) vom Gerät in Zone A und wird in Zone B beendet."""

    def uhr_aus_satz(self, zone, von):
        """Satz der Uhr wie ihn das andere Gerät schreibt, hier gelesen und als laufende Uhr eingesetzt."""
        satz = stempel.satz_text({"art": "ho", "start": von}, stempel.neue_kennung())
        self.assertTrue(stempel.satz_gueltig(satz), satz)
        uhr, _ = stempel.satz_lesen(satz)
        self.assertEqual(uhr["start"].utcoffset(), von.utcoffset(), "der Versatz geht beim Lesen des Satzes nicht verloren")
        self.db.stempel_setzen(uhr["art"], uhr["start"])

    def test_beginn_mit_versatz_ist_gueltig_fuer_jede_zone(self):
        """Der Satz einer Uhr akzeptiert die Versätze −05:00, +01:00 und +09:00 (Reisen in beide Richtungen)."""
        for zone in (NEW_YORK, BERLIN, TOKIO):
            with self.subTest(zone=zone):
                self.assertTrue(stempel.uhr_text_gueltig(stempel.uhr_text({"art": "dst", "start": um(zone, *MONTAG, 9, 0)})))

    def test_sync_uhr_aus_new_york_in_berlin_beenden(self):
        """Uhr seit 09:00 New York (14:00 UTC) vom anderen Gerät, Gehen in Berlin 18:00 (17:00 UTC): 180 Minuten, Tag 07.12., keine Meldung."""
        self.uhr_aus_satz(NEW_YORK, um(NEW_YORK, *MONTAG, 9, 0))
        with self.in_zone(BERLIN):
            self.pruefen(stempel.stop(self.db, um(BERLIN, *MONTAG, 18, 0)), 180, "2026-12-07")

    def test_sync_uhr_aus_berlin_in_new_york_beenden(self):
        """Uhr seit 09:00 Berlin vom anderen Gerät, Gehen in New York 07:00: 240 Minuten; auch ohne laufende Rückfrage an der Wanduhr."""
        self.uhr_aus_satz(BERLIN, um(BERLIN, *MONTAG, 9, 0))
        with self.in_zone(NEW_YORK):
            self.pruefen(stempel.stop(self.db, um(NEW_YORK, *MONTAG, 7, 0)), 240, "2026-12-07")

    def test_sync_uhr_ueber_mitternacht_in_tokio_beenden(self):
        """Uhr seit 23:00 Berlin (22:00 UTC) vom anderen Gerät, Gehen in Tokio 08:00 am 08.12. (23:00 UTC): 60 Minuten, Tag 07.12."""
        self.uhr_aus_satz(BERLIN, um(BERLIN, *MONTAG, 23, 0))
        with self.in_zone(TOKIO):
            self.pruefen(stempel.stop(self.db, um(TOKIO, 2026, 12, 8, 8, 0)), 60, "2026-12-07")


class AelterGespeicherteUhr(Reise):
    """Eine Uhr ohne Versatz (Fassungen vor der Zeitumstellung) gilt weiter als Wanduhr der Zone, in der sie beendet wird (nichts ändert sich)."""

    def test_uhr_ohne_versatz(self):
        """Beginn 09:00 ohne Versatz, Gehen in derselben Zone 13:00: 240 Minuten."""
        with self.in_zone(BERLIN):
            self.db.stempel_setzen("ho", datetime(*MONTAG, 9, 0))
            self.pruefen(stempel.stop(self.db, um(BERLIN, *MONTAG, 13, 0)), 240, "2026-12-07")


class Dienst(unittest.TestCase):
    """Punkt (1) und die Schutzregeln der Schreibwege über den Testdienst, Zone des Dienstes (hier New York) ersetzt."""

    def setUp(self):
        """Dienst mit leerer Datenbank; der Dienst steht in New York (Ersatz von stempel.jetzt und der Ortszeit); Regeln wie Reise."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        konfig.setzen(REGELN)
        self.addCleanup(konfig.zuruecksetzen)
        self.jetzt = um(NEW_YORK, *MONTAG, 9, 0)
        for ziel, wert in ((stempel, ("jetzt", lambda: self.jetzt)), (stempel, ("_ortszeit", ortszeit_von(NEW_YORK))), (stempel, ("_im_ort", im_ort_von(ortszeit_von(NEW_YORK))))):
            p = mock.patch.object(ziel, *wert)
            p.start()
            self.addCleanup(p.stop)

    def rufen(self, methode, pfad, daten=None, kopf=None):
        """Anfrage an den Dienst; Rückgabe (Status, Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_zone_des_dienstes_in_der_antwort(self):
        """Die Antwort auf GET /api/stempel trägt den Versatz des Dienstes (−05:00, auch als −300 Minuten oder −18000 Sekunden in einem Feld mit „versatz“ oder „offset“ im Namen),
        damit die Seite die Wanduhr der Dienstzone zeigt statt der Browserzone. Welches Feld, ist dem Bau überlassen; Probe nur auf den Wert."""
        s, text = self.rufen("GET", "/api/stempel")
        self.assertEqual(s, 200, text)
        self.assertTrue(traegt_versatz(json.loads(text), -300), text)

    def test_versatz_folgt_der_zeitumstellung_zwischen_zwei_antworten(self):
        """Der Dienst nennt den Versatz zum Zeitpunkt der Antwort: am 25.10.2026 in Berlin (+02:00 vor, +01:00 nach der Umstellung) zwei Antworten, zwei Versätze."""
        self.jetzt = datetime(2026, 10, 25, 1, 59, tzinfo=MESZ)
        with mock.patch.object(stempel, "_ortszeit", deutsche_ortszeit), mock.patch.object(stempel, "_im_ort", im_ort_von(deutsche_ortszeit)):
            vorher = json.loads(self.rufen("GET", "/api/stempel")[1])
            self.jetzt = datetime(2026, 10, 25, 2, 10, tzinfo=MEZ)
            nachher = json.loads(self.rufen("GET", "/api/stempel")[1])
        self.assertTrue(traegt_versatz(vorher, 120), vorher)
        self.assertTrue(traegt_versatz(nachher, 60), nachher)

    def test_kommen_und_gehen_ueber_die_route_in_fremder_zone(self):
        """POST start mit Uhrzeit des Dienstes (New York 09:00), später POST stop (New York 13:00): 240 Minuten, kein Fehler."""
        s, text = self.rufen("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "09:00"})
        self.assertEqual(s, 200, text)
        self.jetzt = um(NEW_YORK, *MONTAG, 13, 0)
        s, text = self.rufen("POST", "/api/stempel", {"aktion": "stop"})
        self.assertEqual((s, json.loads(text).get("gebucht_min")), (200, 240), text)

    def test_ohne_json_kopf_abgelehnt(self):
        s, _ = self.rufen("POST", "/api/stempel", {"aktion": "start", "art": "ho"}, {"Content-Type": "text/plain"})
        self.assertEqual((s, self.db.stempel_lesen()), (415, None))

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({"Content-Type": "application/json", "Origin": "https://boese.example"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                s, _ = self.rufen("POST", "/api/stempel", {"aktion": "start", "art": "ho"}, kopf)
                self.assertEqual((s, self.db.stempel_lesen()), (403, None))

    def test_falsche_uhrzeit_ohne_echo_und_ohne_interna(self):
        """Eine unlesbare Uhrzeit (auch ein Versatz im Text, wie ihn eine neue Seite senden könnte) wird mit 400 abgelehnt, ohne Echo der Eingabe und ohne interne Wörter."""
        for beginn in ("<script>x</script>", "99:99", "09:00+09:00", "2026-12-07T09:00:00-05:00x", "9" * 300):
            with self.subTest(beginn=beginn):
                s, text = self.rufen("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": beginn})
                self.assertEqual(s, 400, text)
                self.assertNotIn("<script>", text)
                self.assertNotRegex(text, r"Traceback|tzinfo|utcoffset|datetime\(|ValueError")
        self.assertIsNone(self.db.stempel_lesen())


def traegt_versatz(daten, minuten: int) -> bool:
    """Steht irgendwo in daten der Versatz minuten (Minuten gegen UTC)? Gesucht wird: ein Feld mit „versatz“/„offset“ im Namen und dem Wert in Minuten oder
    Sekunden (±), oder ein Text mit Versatz („±hh:mm“) am Ende einer ISO-Zeit oder allein."""
    text = f"{minuten // 60:+03d}:{abs(minuten) % 60:02d}"
    if isinstance(daten, dict):
        return any((re.search(r"versatz|offset", str(k), re.I) and v in (minuten, minuten * 60, text, text.replace(":", ""))) or traegt_versatz(v, minuten) for k, v in daten.items())
    if isinstance(daten, list):
        return any(traegt_versatz(v, minuten) for v in daten)
    return isinstance(daten, str) and re.fullmatch(rf"(\d{{4}}-\d\d-\d\dT\d\d:\d\d(:\d\d)?)?{re.escape(text)}", daten) is not None


class WebSeite(unittest.TestCase):
    """Punkt (1) am Quelltext der Seite (der Lauf in Chrome liegt in test_gegen_dbg4_2612_web)."""

    def test_uebersprungene_zonenklassen_sind_eingeschaltet(self):
        """ZeitzoneStempeluhr und ZeitzoneEintraege in test_gegen_dbg4_2612_web laufen wieder (kein @unittest.skip(ZONE_OFFEN) mehr)."""
        with open(os.path.join(HIER, "test_gegen_dbg4_2612_web.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotRegex(text, r"@unittest\.skip\(ZONE_OFFEN\)")

    def test_jetztzeit_liest_nicht_nur_die_zone_des_browsers(self):
        """jetztZeit() gibt nicht mehr blind uhrzeitVon(new Date()) zurück: Die Wanduhr der Dienstzone (mit Versatz) fließt ein, sonst bucht der Server (Docker) in fremder Browserzone verschoben."""
        rumpf = webtext.block(webtext.lesen("stempeluhr.js"), "function jetztZeit(")
        self.assertNotRegex(rumpf.replace(" ", ""), r"returnuhrzeitVon\(newDate\(\)\);?\}")

    def test_vorschau_zeitumstellung_nutzt_die_dienstzone(self):
        """tagblatt.js (bloeckeRechnen) entscheidet „Tag der Zeitumstellung“ nicht mit getTimezoneOffset oder den Feldern der Browserzone eines Date."""
        text = webtext.lesen("bausteine/tagblatt.js")
        rumpf = webtext.block(text, "function bloeckeRechnen(")
        self.assertNotRegex(rumpf, r"getTimezoneOffset|\.getHours\(|new Date\(\s*\w+\s*\+\s*[\"']T")


class Android(unittest.TestCase):
    """Punkt (2): Meldung und „Soll um“ formatieren eine Uhrzeit nicht mit der Zone des Geräts (Quelltextprüfung; am Gerät nur messbar, wenn der AVD frei ist)."""

    JAVA = os.path.join(WURZEL, "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app")

    def lesen(self, name) -> str:
        """Quelltext einer Java-Datei der Hülle."""
        with open(os.path.join(self.JAVA, name), encoding="utf-8") as f:
            return f.read()

    def test_widget_seit_formatiert_nicht_mit_der_zone_des_geraets(self):
        """Widget.seit (Beginn, Pause, „Soll um“, auch von Uhrmeldung benutzt) setzt die Zone der Buchung ausdrücklich (setTimeZone mit dem Versatz der Buchung)
        oder bekommt den fertigen Text von der Seite; ein bloßes new SimpleDateFormat(...).format(new Date(...)) nimmt die Zone des Geräts und weicht nach der Reise von der App ab."""
        rumpf = webtext.block(self.lesen("Widget.java"), "static String seit(")
        self.assertTrue(re.search(r"setTimeZone|Versatz|versatz|offset|Offset", rumpf) or "SimpleDateFormat" not in rumpf, rumpf)

    def test_uhrmeldung_nimmt_dieselbe_uhrzeit_wie_die_app(self):
        """Uhrmeldung zeigt Beginn und „Soll um“ über Widget.seit oder den Text der Seite, nie über ein eigenes Format mit der Zone des Geräts."""
        text = self.lesen("Uhrmeldung.java")
        self.assertNotRegex(text, r"new SimpleDateFormat\(")

    def test_erinnerung_zeigt_die_uhrzeit_der_buchung(self):
        """Die Uhrzeit des Endes der Regelarbeitszeit in der Erinnerung (Erinnerung.java) wird nicht ohne ausdrückliche Zone formatiert (Zuständig: Team der Erinnerung; hier nur festgestellt)."""
        for zeile in self.lesen("Erinnerung.java").splitlines():
            if 'new SimpleDateFormat("HH:mm"' in zeile:
                self.assertRegex(zeile, r"setTimeZone|Versatz|offset", zeile)


class ErstellungsGrenzen(unittest.TestCase):
    """Die Zählregeln und der Rechenkern bleiben unberührt: die Tagesrechnung kennt keine Zone."""

    def test_tagesrechnung_ohne_zone(self):
        """regeln.py kennt weder Zone noch Versatz: Die Zone steckt allein in stempel (Achse) und der Hülle."""
        with open(os.path.join(WURZEL, "app", "kern", "regeln.py"), encoding="utf-8") as f:
            self.assertNotRegex(f.read(), r"tzinfo|utcoffset|astimezone")


if __name__ == "__main__":
    unittest.main()
