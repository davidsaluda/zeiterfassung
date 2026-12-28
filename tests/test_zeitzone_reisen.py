# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zeitzone auf Reisen (Entscheidung des Entwicklers 27.12.2026): Eine laufende Uhr zeigt überall die Uhrzeit, mit der sie gebucht wurde; gerechnet wird in
echten Minuten, gebucht auf den Tag des Beginns. Die Zone des Rechenkerns ist die des Betriebssystems; hier ersetzt ein fester Versatz sie (ohne tzdata),
alle Zeiten sind erfunden."""
import os
import sys
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest import mock

from daten import konfig, stempel
from kern import bericht, zutun
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sync_uhr import ZweiGeraete  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.vorlage import frisch  # noqa: E402

BERLIN = timezone(timedelta(hours=1))
NEW_YORK = timezone(timedelta(hours=-5))
TOKIO = timezone(timedelta(hours=9))
TAG = (2026, 12, 7)                                        # Montag, Wintertag


def um(zone, stunde, minute=0, tage=0) -> datetime:
    """Zeitpunkt am Montag (plus tage) um stunde:minute Wanduhr in der Zone zone."""
    return datetime(*TAG, stunde, minute, tzinfo=zone) + timedelta(days=tage)


@contextmanager
def zone_des_geraets(zone):
    """Das Betriebssystem steht in der festen Zone zone (stempel._ortszeit und _im_ort)."""
    with mock.patch.object(stempel, "_ortszeit", lambda wand: wand.replace(tzinfo=zone) if wand.tzinfo is None else wand.astimezone(zone)), \
            mock.patch.object(stempel, "_im_ort", lambda t: t.astimezone(zone)):
        yield


class MitDb(unittest.TestCase):
    """Eine frische Datenbank je Test; Regeln zurück am Ende."""

    def setUp(self):
        """Frische Datenbank, Regeln zurück am Ende."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)

    def kommen(self, start: datetime, art="ho"):
        """Startet die Uhr zur Zeit start (aware), das Gerät steht in der Zone von start."""
        with zone_des_geraets(start.tzinfo):
            stempel.start(self.db, art, start)

    def gehen(self, geraet, echt: datetime, **mehr):
        """Gehen auf einem Gerät in der Zone geraet zum Zeitpunkt echt wie die Route: jetzt(db) der Uhr, dann stop."""
        with zone_des_geraets(geraet):
            jetzt = stempel.jetzt_der_uhr(self.db, echt.astimezone(geraet))
            return stempel.stop(self.db, jetzt, **mehr)


class UhrzeitDerBuchung(MitDb):
    """Die laufende Uhr zeigt die Uhrzeit der Buchung, auch in einer anderen Zone des Rechenkerns."""

    def test_status_zeigt_beginn_der_buchung_und_echte_dauer(self):
        """Beginn 09:00 in New York, das Gerät steht jetzt in Berlin (17:00): Beginn 09:00, 2 Stunden (11:00 New York)."""
        self.kommen(um(NEW_YORK, 9))
        with zone_des_geraets(BERLIN):
            jetzt = stempel.jetzt_der_uhr(self.db, um(NEW_YORK, 11).astimezone(BERLIN))
            st = stempel.status(self.db, jetzt)
        self.assertEqual((st["start_text"], st["start_datum"], st["sekunden"]), ("09:00", "2026-12-07", 7200))

    def test_versatz_ist_der_der_uhr_solange_sie_laeuft(self):
        """Die Seite zeigt die Zeit der Buchung: Versatz der laufenden Uhr (New York -300), ohne Uhr der des Geräts (Berlin 60)."""
        self.kommen(um(NEW_YORK, 9))
        echt = um(NEW_YORK, 11).astimezone(BERLIN)
        with zone_des_geraets(BERLIN):
            self.assertEqual(stempel.versatz_angaben(self.db, echt)["versatz_min"], -300)
            self.gehen(BERLIN, echt)
            self.assertEqual(stempel.versatz_angaben(self.db, echt)["versatz_min"], 60)

    def test_ohne_reise_aendert_sich_nichts(self):
        """Uhr und Gerät in derselben Zone: jetzt bleibt die Ortszeit mit Versatz, der Versatz ist der des Geräts."""
        self.kommen(um(BERLIN, 9))
        with zone_des_geraets(BERLIN):
            echt = um(BERLIN, 10)
            self.assertEqual(stempel.jetzt_der_uhr(self.db, echt), echt)
            self.assertEqual(stempel.versatz_angaben(self.db, echt), {"versatz_min": 60})


class GehenInAndererZone(MitDb):
    """Uhr in Zone A gestartet, in Zone B beendet: keine Meldung, echte Minuten, Buchung am Tag des Beginns."""

    def test_nach_westen(self):
        """Beginn 09:00 Berlin, sechs echte Stunden später Gehen in New York (dort 09:00): am Tag des Beginns, 6 Stunden."""
        self.kommen(um(BERLIN, 9))
        r = self.gehen(NEW_YORK, um(BERLIN, 15))
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"] + r["pause_min"]), ("2026-12-07", 360))

    def test_nach_osten(self):
        """Beginn 09:00 New York, fünf echte Stunden später Gehen in Tokio (dort 04:00 am Folgetag): am Tag des Beginns, 5 Stunden, kein „vor dem Beginn“."""
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        r = (self.kommen(um(NEW_YORK, 9)), self.gehen(TOKIO, um(NEW_YORK, 14)))[1]
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"] + r["pause_min"]), ("2026-12-07", 300))

    def test_gehen_ohne_uhrzeit_meldet_nie_ende_vor_beginn_oder_zukunft(self):
        """Hin und zurück, nach Osten und Westen, Gehen ohne Uhrzeit: nie „Das Ende liegt vor dem Beginn“ oder „in der Zukunft“."""
        for start_zone, ziel in ((BERLIN, NEW_YORK), (NEW_YORK, BERLIN), (NEW_YORK, TOKIO), (TOKIO, NEW_YORK), (BERLIN, TOKIO), (TOKIO, BERLIN)):
            for stunden in (1, 3, 6):
                with self.subTest(von=start_zone, nach=ziel, stunden=stunden):
                    self.setUp()
                    self.kommen(um(start_zone, 12))
                    try:
                        r = self.gehen(ziel, um(start_zone, 12) + timedelta(hours=stunden))
                    except stempel.StempelFehler as e:
                        self.fail(str(e))
                    self.assertEqual(r["gebucht_datum"], "2026-12-07")
                    self.assertEqual(r["gebucht_min"] + r["pause_min"], stunden * 60)

    def test_ueber_mitternacht_der_buchung(self):
        """Beginn 23:00 Tokio, Gehen 02:00 Tokio-Zeit des Folgetags (Gerät in New York, 12:00): gebucht am Tag des Beginns, drei echte Stunden."""
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        self.kommen(um(TOKIO, 23))
        r = self.gehen(NEW_YORK, um(TOKIO, 23) + timedelta(hours=3))
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"]), ("2026-12-07", 180))

    def test_neustart_der_app_dazwischen(self):
        """Eine neu geöffnete Datenbank (Neustart) liest die Uhr wie vorher; die Zone des Geräts hat gewechselt."""
        pfad = self.db.pfad
        self.kommen(um(NEW_YORK, 9))
        self.db = frisch(pfad)
        r = self.gehen(BERLIN, um(NEW_YORK, 12))
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"] + r["pause_min"]), ("2026-12-07", 180))

    def test_kappzeit_gilt_in_der_zeit_der_buchung(self):
        """Beginn 12:00 Tokio, Gehen neun echte Stunden später in New York: Die Regelarbeitszeit endet um 20:00 Tokio-Zeit, der Rest ist Kappzeit (8 Stunden zählen)."""
        r = (self.kommen(um(TOKIO, 12)), self.gehen(NEW_YORK, um(TOKIO, 12) + timedelta(hours=9)))[1]
        self.assertEqual(r["gebucht_min"] + r["pause_min"], 8 * 60)

    def test_beginn_korrigieren_bleibt_in_der_zone_der_buchung(self):
        """„Beginn ändern“ unterwegs: 08:30 gilt in der Zone der Buchung, die Uhr behält ihre Zone."""
        self.kommen(um(NEW_YORK, 9))
        with zone_des_geraets(BERLIN):
            jetzt = stempel.jetzt_der_uhr(self.db, um(NEW_YORK, 11).astimezone(BERLIN))
            st = stempel.beginn_korrigieren(self.db, jetzt, "08:30")
            self.assertEqual(st["start_text"], "08:30")
            self.assertEqual(self.db.stempel_lesen()["start"].utcoffset(), NEW_YORK.utcoffset(None))


class SyncTagNebenFremderUhr(MitDb):
    """„Zu tun“ und „Daten prüfen“ suchen bis zum Tag der Uhr-Wanduhr, auch wenn sie dem Rechenkern schon einen Tag voraus ist."""

    def test_tag_nach_mitternacht_der_uhr_aus_tokio(self):
        """Uhr seit Montag 09:00 Tokio, jetzt Dienstag 00:45 Tokio (Gerät in Berlin: noch Montag 16:45); ein übernommener Dienstag 00:30 bis 01:00 schneidet sie."""
        self.kommen(um(TOKIO, 9))
        self.db.tag_setzen((um(TOKIO, 9) + timedelta(days=1)).date(), 0, 30, "", "", kommen=30, gehen=60)
        echt = um(TOKIO, 9, tage=1).replace(hour=0, minute=45)
        with zone_des_geraets(BERLIN):
            tage = stempel.tage_an_der_uhr(self.db, echt.astimezone(BERLIN))
        self.assertEqual([d.isoformat() for d, _ in tage], ["2026-12-08"])


class ZuTunNebenFremderUhr(MitDb):
    """„Zu tun“ vergleicht den Beginn der Uhr mit der Wanduhr der Uhr, nicht mit dem Datum des Rechenkerns."""

    def zutun_ids(self, geraet, echt: datetime) -> list:
        """Kennungen von „stempel-kuenftig“ und „stempel-offen“ aus „Zu tun“ auf einem Gerät in der Zone geraet; heute wie die Route: Wanduhr des Geräts ohne Versatz."""
        with zone_des_geraets(geraet):
            heute = echt.astimezone(geraet).replace(tzinfo=None)
            return [e["id"] for e in zutun.eintraege(self.db, heute, {}) if e["id"] in ("stempel-kuenftig", "stempel-offen")]

    def test_uhr_aus_tokio_ist_nicht_kuenftig(self):
        """Beginn 08.12. 00:30 Tokio (Montag 16:30 in Berlin), jetzt Montag 16:45 in Berlin = Dienstag 00:45 Tokio: kein roter Hinweis „beginnt erst am 08.12.“."""
        self.kommen(um(TOKIO, 0, 30, tage=1))
        self.assertEqual(self.zutun_ids(BERLIN, um(BERLIN, 16, 45)), [])

    def test_gehen_vergessen_zaehlt_in_der_zeit_der_uhr(self):
        """Beginn 09:00 Tokio, jetzt Montag 11:00 in Berlin = 19:00 Tokio: zehn Stunden, also offen (in Berlin gerechnet wären es nur zwei)."""
        self.kommen(um(TOKIO, 9))
        self.assertEqual(self.zutun_ids(BERLIN, um(BERLIN, 11)), ["stempel-offen"])

    def test_echt_kuenftige_uhr_bleibt_rot(self):
        """Beginn 09.12. 09:00 Tokio, jetzt Montag 11:00 in Berlin = 19:00 Tokio am 07.12.: weiter „beginnt erst“."""
        self.kommen(um(TOKIO, 9, tage=2))
        self.assertEqual(self.zutun_ids(BERLIN, um(BERLIN, 11)), ["stempel-kuenftig"])


class UhrVomAnderenGeraet(ZweiGeraete):
    """Eine Uhr, die ein Gerät in einer anderen Zone gestartet hat, kommt beim Synchronisieren mit ihrer Zone an und endet ohne Meldung."""

    def test_uhr_aus_new_york_endet_in_berlin(self):
        """A (New York) startet 09:00; B (Berlin) übernimmt die Uhr, zeigt 09:00 und bucht nach drei echten Stunden drei Stunden am Tag des Beginns."""
        self.a.uhr = lambda: um(NEW_YORK, 9).astimezone(timezone.utc)
        self.jetzt = um(NEW_YORK, 9)
        with zone_des_geraets(NEW_YORK):
            stempel.start(self.a, "ho", um(NEW_YORK, 9))
        self.holen(self.b, self.a)
        echt = um(NEW_YORK, 12).astimezone(BERLIN)
        with zone_des_geraets(BERLIN):
            jetzt = stempel.jetzt_der_uhr(self.b, echt)
            self.assertEqual(stempel.status(self.b, jetzt)["start_text"], "09:00")
            self.assertEqual(stempel.versatz_angaben(self.b, echt)["versatz_min"], -300)
            r = stempel.stop(self.b, jetzt)
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"] + r["pause_min"]), ("2026-12-07", 180))


class AnsichtMitLaufenderUhr(MitDb):
    """Tag, Woche und Monat rechnen die laufende Uhr aus einer anderen Zone wie „Gehen“ jetzt: in der Zone ihrer Buchung."""

    def tag_am_montag(self, geraet):
        """Der Montag der Woche (Seite Tag) mit der laufenden Uhr, gerechnet auf einem Gerät in der Zone geraet."""
        echt = um(NEW_YORK, 12).astimezone(geraet)
        with zone_des_geraets(geraet):
            jetzt = stempel.jetzt_der_uhr(self.db, echt)
            woche = stempel.mit_eintraegen(self.db, bericht.woche(self.db, 2026, 50, konfig.CFG["zeitformat"]), konfig.CFG["zeitformat"], seite_tag=True, jetzt=jetzt)
        return next(t for t in woche["tage"] if t["datum"] == "2026-12-07")

    def test_ansicht_gleicht_der_im_geraet_der_buchung(self):
        """Gebucht 07:00 bis 08:00 und Uhr seit 09:00 in New York: Auf einem Gerät in Berlin (jetzt 12:00 New York) rechnet die Seite Tag wie auf einem in New York."""
        self.kommen(um(NEW_YORK, 7))
        self.gehen(NEW_YORK, um(NEW_YORK, 8))
        self.kommen(um(NEW_YORK, 9))
        daheim = self.tag_am_montag(NEW_YORK)
        self.assertEqual(self.tag_am_montag(BERLIN), daheim)
        self.assertEqual(daheim["ho"], "01:00")

    def test_speichern_neben_der_uhr_prueft_die_zeit_der_buchung(self):
        """Uhr seit 09:00 New York, jetzt 12:00 New York, aber das Gerät in Berlin (18:00 Ortszeit): Ein Eintrag 10:00 bis 11:00 schneidet die Uhr, einer 13:00 bis 14:00 nicht
        (ohne die Umrechnung schnitte er sie, weil 18:00 Berlin als 18:00 New York gälte)."""
        self.kommen(um(NEW_YORK, 9))
        ortszeit = um(NEW_YORK, 12).astimezone(BERLIN).replace(tzinfo=None)
        tag = um(NEW_YORK, 9).date()
        with zone_des_geraets(BERLIN):
            stempel.neben_der_uhr(self.db, tag, [(13 * 60, 14 * 60)], ortszeit)
            with self.assertRaises(stempel.StempelFehler):
                stempel.neben_der_uhr(self.db, tag, [(10 * 60, 11 * 60)], ortszeit)

    def test_tagesziel_rechnet_in_der_zeit_der_buchung(self):
        """Das Tagesziel der Karte Heute: Uhr seit 09:00 New York, jetzt 12:00 New York: Beginn 09:00 und 3 Stunden Zuwachs."""
        self.kommen(um(NEW_YORK, 9))
        echt = um(NEW_YORK, 12).astimezone(BERLIN)
        with zone_des_geraets(BERLIN):
            beginn, zuwachs, _ = stempel.tagesziel(self.db, stempel.jetzt_der_uhr(self.db, echt), um(NEW_YORK, 9).date())
        self.assertEqual((beginn.strftime("%H:%M"), zuwachs), ("09:00", 180))


class VersatzWechsel(unittest.TestCase):
    """versatz_angaben nennt die nächste Zeitumstellung der Zone des Geräts in den nächsten 48 Stunden (Wechsel, Sprung in Minuten)."""

    @staticmethod
    def zone(t: datetime) -> timezone:
        """Erfundene Zone mit Umstellung am 08.12.2026 um 12:00 UTC von +1 auf +2."""
        return timezone(timedelta(hours=2 if t >= datetime(2026, 12, 8, 12, tzinfo=timezone.utc) else 1))

    def test_wechsel_in_den_naechsten_48_stunden(self):
        """Die Umstellung am 08.12. 12:00 Weltzeit liegt in 24 Stunden: Zeitpunkt und neuer Versatz stehen in der Antwort; zwei Tage danach nichts mehr."""
        db = mock.Mock(stempel_lesen=lambda: None)
        with mock.patch.object(stempel, "_im_ort", lambda t: t.astimezone(self.zone(t))):
            a = stempel.versatz_angaben(db, datetime(2026, 12, 7, 13, 30, tzinfo=timezone(timedelta(hours=1))))
            ohne = stempel.versatz_angaben(db, datetime(2026, 12, 9, 13, 30, tzinfo=timezone(timedelta(hours=2))))
        self.assertEqual(a["versatz_min"], 60)
        self.assertEqual(a["versatz_wechsel"], [int(datetime(2026, 12, 8, 12, tzinfo=timezone.utc).timestamp() * 1000), 120])
        self.assertNotIn("versatz_wechsel", ohne)


if __name__ == "__main__":
    unittest.main()
