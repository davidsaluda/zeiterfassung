# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Debugging 29.11.2026, Team jahreswechsel (unabhängig von tests/test_jahreswechsel_debug.py geschrieben): Zeitumstellung 2026/2027
in der Stempeluhr und über die Route /api/stempel (Dauer in echten Minuten, Kappzeit nach der Wanduhr, normale Tage unverändert, 0 Minuten,
Mitternacht), Sicherheit der Route (JSON-Kopf, Origin, Fehler ohne Echo), Jahreswechsel und Schaltjahr 2028, Elternzeit ab Monatsmitte.
Jede Erwartung ist von Hand gerechnet (Herleitung neben der Zahl). Nur Wegwerf-Datenbanken, nie die echte Datenbank."""
import http.client
import json
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import server
from daten import konfig, stempel
from routen import routen_bericht, routen_zeiten
from kern import bericht, regeln, urlaub as ur
from kern.regeln import Abschnitt
from tests.test_gegen_resturlaub import heute_ist
from tests.vorlage import SERVER_TAKT, frisch

MEZ, MESZ = timezone(timedelta(hours=1)), timezone(timedelta(hours=2))
# Sommerzeit in Deutschland: (Beginn So 02:00 MEZ, Ende So 03:00 MESZ) als Wanduhr
SOMMERZEIT = {2026: (datetime(2026, 3, 29, 2), datetime(2026, 10, 25, 3)), 2027: (datetime(2027, 3, 28, 2), datetime(2027, 10, 31, 3)),
              2028: (datetime(2028, 3, 26, 2), datetime(2028, 10, 29, 3))}


def deutsche_ortszeit(wand: datetime) -> datetime:
    """Wanduhr ohne Versatz als deutsche Ortszeit; in der doppelten Herbststunde ist fold=0 die Sommerzeit, fold=1 die Winterzeit."""
    an, aus = SOMMERZEIT[wand.year]
    w = wand.replace(tzinfo=None, fold=0)
    doppelt = aus - timedelta(hours=1) <= w < aus
    return w.replace(tzinfo=MEZ if (w < an or w >= aus or (doppelt and wand.fold)) else MESZ)


class Uhr(unittest.TestCase):
    """Stempeluhr direkt mit Zeitpunkten mit Versatz, deutsche Ortszeit erfunden (unabhängig vom Rechner)."""

    def setUp(self):
        """Legt eine frische Datenbank an, setzt die Voreinstellungen vor und nach dem Test zurück und rechnet mit erfundener deutscher
        Ortszeit."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        p = mock.patch.object(stempel, "_ortszeit", deutsche_ortszeit)
        p.start()
        self.addCleanup(p.stop)

    def dauer(self, von: datetime, bis: datetime, **regel) -> dict:
        """Kommen um von, Gehen um bis (beide mit Versatz) unter den Regeln „regel“; Antwort von stop."""
        konfig.setzen(regel)
        stempel.start(self.db, "dst", von)
        return stempel.stop(self.db, bis)


class ZeitumstellungGegen(Uhr):
    """Dauer echter Minuten und Kappzeit nach der Wanduhr in den Umstellungsnächten; Tage ohne Umstellung bleiben wie vorher."""

    def test_fruehjahr_2026_vor_kappzeit_ab_echte_minuten(self):
        # 29.03.2026 liegt vor regeln.KAPPZEIT_AB: keine Kappzeit; 01:30 MEZ bis 07:00 MESZ = 4:30 echt, unter 6 Stunden keine Pause = 270
        self.assertEqual(self.dauer(datetime(2026, 3, 29, 1, 30, tzinfo=MEZ), datetime(2026, 3, 29, 7, 0, tzinfo=MESZ))["gebucht_min"], 270)

    def test_herbst_2026_doppelte_stunde_echte_minuten(self):
        # 25.10.2026 02:15 MESZ bis 02:15 MEZ = genau 60 Minuten, obwohl die Wanduhr dasselbe zeigt
        self.assertEqual(self.dauer(datetime(2026, 10, 25, 2, 15, tzinfo=MESZ), datetime(2026, 10, 25, 2, 15, tzinfo=MEZ))["gebucht_min"], 60)

    def test_herbst_2027_beginn_in_doppelter_stunde_mit_kappzeit(self):
        # 31.10.2027 02:30 MESZ bis 06:30 MEZ: Wanduhr vor 06:00 ist Kappzeit, es zählt 06:00–06:30 = 30
        self.assertEqual(self.dauer(datetime(2027, 10, 31, 2, 30, tzinfo=MESZ), datetime(2027, 10, 31, 6, 30, tzinfo=MEZ))["gebucht_min"], 30)

    def test_eine_minute_ueber_die_luecke(self):
        # 28.03.2027 01:59 MEZ bis 03:00 MESZ = 1 echte Minute (die Wanduhr springt 61 Minuten)
        self.assertEqual(self.dauer(datetime(2027, 3, 28, 1, 59, tzinfo=MEZ), datetime(2027, 3, 28, 3, 0, tzinfo=MESZ),
                                    regelzeit_an=False)["gebucht_min"], 1)

    def test_null_minuten_in_derselben_minute(self):
        # Kommen 03:00:10, Gehen 03:00:50 MESZ: Sekunden fallen weg, 0 Minuten
        r = self.dauer(datetime(2027, 3, 28, 3, 0, 10, tzinfo=MESZ), datetime(2027, 3, 28, 3, 0, 50, tzinfo=MESZ), regelzeit_an=False)
        self.assertEqual(r["gebucht_min"], 0)

    def test_kappzeit_um_20_uhr_am_umstellungstag(self):
        # 28.03.2027 19:00 bis 21:00 MESZ: beide nach der Umstellung, es zählt 19:00–20:00 = 60
        self.assertEqual(self.dauer(datetime(2027, 3, 28, 19, 0, tzinfo=MESZ), datetime(2027, 3, 28, 21, 0, tzinfo=MESZ))["gebucht_min"], 60)

    def test_tag_nach_der_umstellung_unveraendert(self):
        # Mo 29.03.2027 05:00 bis 07:00 MESZ: Kappzeit bis 06:00, es zählt 60 (keine Verschiebung an einem Tag ohne Umstellung)
        self.assertEqual(self.dauer(datetime(2027, 3, 29, 5, 0, tzinfo=MESZ), datetime(2027, 3, 29, 7, 0, tzinfo=MESZ))["gebucht_min"], 60)

    def test_normaler_sommertag_mit_versatz(self):
        # Di 01.06.2027 08:00 bis 12:00 MESZ = 240, kein Versatz-Fehler
        self.assertEqual(self.dauer(datetime(2027, 6, 1, 8, 0, tzinfo=MESZ), datetime(2027, 6, 1, 12, 0, tzinfo=MESZ))["gebucht_min"], 240)

    def test_normaler_wintertag_mit_pflichtpause(self):
        # Mo 11.01.2027 08:00 bis 16:30 MEZ = 8:30, über 6 Stunden höchstens 30 Minuten Pause = 480
        self.assertEqual(self.dauer(datetime(2027, 1, 11, 8, 0, tzinfo=MEZ), datetime(2027, 1, 11, 16, 30, tzinfo=MEZ))["gebucht_min"], 480)

    def test_herbst_ueber_mitternacht_auf_den_samstag(self):
        # Sa 30.10.2027 22:00 MESZ bis So 31.10. 04:00 MEZ = 7 Stunden echt, Pause 30 = 390, gebucht auf den Tag des Beginns
        r = self.dauer(datetime(2027, 10, 30, 22, 0, tzinfo=MESZ), datetime(2027, 10, 31, 4, 0, tzinfo=MEZ),
                       regelzeit_an=False, **{konfig.MITTERNACHT_REGEL: True})
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (390, "2027-10-30"))

    def test_doppelte_stunde_zaehlt_nie_doppelt(self):
        # gebucht 02:10–02:50 MESZ; dieselbe Wanduhr in der Winterzeit (02:10–02:50 MEZ) darf die gebuchte Spanne nicht überschreiben
        # oder doppelt zählen: entweder abgelehnt oder zusammen höchstens 80 Minuten
        konfig.setzen({"regelzeit_an": False})
        stempel.start(self.db, "dst", datetime(2027, 10, 31, 2, 10, tzinfo=MESZ))
        stempel.stop(self.db, datetime(2027, 10, 31, 2, 50, tzinfo=MESZ))
        try:
            stempel.start(self.db, "dst", datetime(2027, 10, 31, 2, 10, tzinfo=MEZ))
            stempel.stop(self.db, datetime(2027, 10, 31, 2, 50, tzinfo=MEZ))
        except stempel.StempelFehler:
            pass
        tag = next(t for t in self.db.tage(2027) if t.datum == date(2027, 10, 31))
        self.assertIn(tag.dst, (40, 80))


class JahreswechselUndSchaltjahr(Uhr):
    """Uhr über Silvester und über den Schalttag mit Versatz; Limits und Konten im Schaltjahr 2028."""

    def test_silvester_mit_versatz(self):
        # 31.12.2026 23:00 MEZ bis 01.01.2027 00:30 MEZ = 90, gebucht auf Silvester, 2027 leer
        r = self.dauer(datetime(2026, 12, 31, 23, 0, tzinfo=MEZ), datetime(2027, 1, 1, 0, 30, tzinfo=MEZ),
                       regelzeit_an=False, **{konfig.MITTERNACHT_REGEL: True})
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"], self.db.tage(2027)), (90, "2026-12-31", []))

    def test_ueber_den_schalttag(self):
        # 28.02.2028 22:00 bis 29.02. 01:00 = 180 auf den 28.02.; 29.02. 22:00 bis 01.03. 00:15 = 135 auf den 29.02.
        a = self.dauer(datetime(2028, 2, 28, 22, 0, tzinfo=MEZ), datetime(2028, 2, 29, 1, 0, tzinfo=MEZ),
                       regelzeit_an=False, **{konfig.MITTERNACHT_REGEL: True})
        b = self.dauer(datetime(2028, 2, 29, 22, 0, tzinfo=MEZ), datetime(2028, 3, 1, 0, 15, tzinfo=MEZ))
        self.assertEqual([(a["gebucht_min"], a["gebucht_datum"]), (b["gebucht_min"], b["gebucht_datum"])],
                         [(180, "2028-02-28"), (135, "2028-02-29")])

    def test_kind_krank_limit_2028(self):
        # gesetzlich: 2024 bis 2026 15 Tage, danach 10 (auch im Schaltjahr 2028); Beamte Bayern 8
        self.assertEqual([regeln.kind_krank_max(j) for j in (2024, 2027, 2028)], [15, 10, 10])
        konfig.setzen({"kind_krank_dienst": "beamte_by"})
        self.assertEqual(regeln.kind_krank_max(2028), 8)

    def test_angespart_2025_bis_2028(self):
        # Herkunft 2025 nutzbar bis 2025 + 3 = 2028, verfällt am 31.12.2028; 2024 ist 2028 nicht mehr nutzbar, ältestes nutzbares = 2025
        self.db.konto_setzen(2024, 4)
        self.db.konto_setzen(2025, 6)
        self.assertEqual(ur.verfaellt_am(2025), date(2028, 12, 31))
        with heute_ist(date(2028, 2, 29)):
            u = bericht.urlaub_stand(self.db, 2028)
        self.assertEqual(([(k["herkunft"], k["nutzbar"]) for k in u["konten"]], u["naechstes_konto"]), ([(2024, False), (2025, True)], 2025))

    def test_urlaub_am_schalttag_zaehlt(self):
        # Di 29.02.2028 Urlaub: 1 Tag genommen, Rest 30 − 1 = 29
        self.db.tag_setzen(date(2028, 2, 29), 0, 0, "urlaub", "")
        with heute_ist(date(2028, 3, 1)):
            u = bericht.urlaub_stand(self.db, 2028)
        self.assertEqual((u["genommen"], u["rest"]), (1, 29.0))


class ElternzeitAbMonatsmitte(unittest.TestCase):
    """Elternzeit ab Mo 15.03.2027 bis 30.04., danach Teilzeit 30 Stunden Mo–Do ab 01.05."""

    def setUp(self):
        """Legt eine frische Datenbank mit Elternzeit 15.03. bis 30.04.2027 und Teilzeit 30 Stunden Mo–Do ab 01.05.2027 an."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db.abschnitt_speichern(Abschnitt(date(2027, 3, 15), date(2027, 4, 30), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.db.abschnitt_speichern(Abschnitt(date(2027, 5, 1), date(2027, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.db.tag_setzen(date(2027, 1, 1), 0, 0, "", "Beginn")   # erster Eintrag: Soll zählt erst ab dem Erfassungsbeginn (Abnahme 16.12.2026)

    def monat(self, m: int) -> dict:
        """Monatsbericht 2027 mit „heute“ am Jahresende."""
        with heute_ist(date(2027, 12, 31)):
            return bericht.monat(self.db, 2027, m)

    def test_maerz_halb_soll_halb_elternzeit(self):
        # Soll 01.–12.03. = 10 Tage × 8:00 = 80:00; Elternzeit 15.–31.03. ohne Karfreitag 26.03. und Ostermontag 29.03. = 11 Tage
        r = self.monat(3)
        self.assertEqual((r["summe"]["soll_tage"], r["text"]["soll"], r["summe"]["elternzeit_tage"]), (10, "80:00", 11))

    def test_teilzeit_freitag_ohne_soll(self):
        # Mai 2027: 17 Tage Mo–Do ohne Himmelfahrt 06.05., Pfingstmontag 17.05. und Fronleichnam 27.05. = 14 Tage × 7:30 = 105:00; Freitage ohne Soll
        r = self.monat(5)
        self.assertEqual((r["summe"]["soll_tage"], r["text"]["soll"]), (14, "105:00"))


class Wanduhr(datetime):
    """datetime, dessen now() die eingestellte Wanduhr liefert (ohne Versatz, fold wie am Rechner)."""
    wand = datetime(2027, 1, 1)

    @classmethod
    def now(cls, tz=None):
        """Die eingestellte Wanduhr (mit tz: derselbe Zeitpunkt in tz)."""
        w = cls.wand
        if tz:
            return deutsche_ortszeit(w).astimezone(tz)
        return cls(w.year, w.month, w.day, w.hour, w.minute, w.second, fold=w.fold)


class StempelRouteGegen(unittest.TestCase):
    """POST/GET /api/stempel über den Testdienst: Zeitumstellung mit Versatz und die Schutzregeln der Schreibzugriffe."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank, schaltet die Regelarbeitszeit aus und räumt nach dem Test auf."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        konfig.setzen({"regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)
        for mod, name, wert in ((stempel, "_ortszeit", deutsche_ortszeit), (stempel, "datetime", Wanduhr),
                                (routen_zeiten, "datetime", Wanduhr), (routen_bericht, "datetime", Wanduhr)):
            p = mock.patch.object(mod, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def rufen(self, methode: str, wand: datetime, daten=None, kopf=None) -> tuple:
        """Anfrage an /api/stempel zur Wanduhr „wand“; Rückgabe (Status, Antwort als Text)."""
        Wanduhr.wand = wand
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request(methode, "/api/stempel", body=json.dumps(daten).encode() if daten is not None else None,
                      headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def kommen_gehen(self, kommen: datetime, gehen: datetime) -> dict:
        """Kommen und Gehen über die Route; Antwort des Gehens als dict (Status muss 200 sein)."""
        self.assertEqual(self.rufen("POST", kommen, {"aktion": "start", "art": "dst"})[0], 200)
        s, b = self.rufen("POST", gehen, {"aktion": "stop"})
        self.assertEqual(s, 200, b)
        return json.loads(b)

    def test_herbst_2027_gleiche_wanduhr_eine_stunde(self):
        # 31.10.2027 02:30 (fold 0, MESZ) bis 02:30 (fold 1, MEZ) = 60 echte Minuten bei gleicher Wanduhr
        self.assertEqual(self.kommen_gehen(datetime(2027, 10, 31, 2, 30), datetime(2027, 10, 31, 2, 30, fold=1))["gebucht_min"], 60)

    def test_fruehjahr_2026_halbe_stunde(self):
        # 29.03.2026 01:45 MEZ bis 03:15 MESZ = 30 echte Minuten
        self.assertEqual(self.kommen_gehen(datetime(2026, 3, 29, 1, 45), datetime(2026, 3, 29, 3, 15))["gebucht_min"], 30)

    def test_status_in_der_doppelten_stunde_nie_negativ(self):
        # Uhr seit 02:40 MESZ, jetzt 02:10 MEZ: 30 Minuten = 1800 Sekunden, Beginn in der Wanduhr
        self.rufen("POST", datetime(2027, 10, 31, 2, 40), {"aktion": "start", "art": "ho"})
        r = json.loads(self.rufen("GET", datetime(2027, 10, 31, 2, 10, fold=1))[1])
        self.assertEqual((r["laeuft"], r["start_text"], r["sekunden"]), (True, "02:40", 1800))

    def test_ohne_json_kopf_abgelehnt(self):
        s, _ = self.rufen("POST", datetime(2027, 3, 28, 1, 30), {"aktion": "start", "art": "dst"}, {"Content-Type": "text/plain"})
        self.assertEqual((s, self.db.stempel_lesen()), (415, None))

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({"Content-Type": "application/json", "Origin": "https://boese.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                s, _ = self.rufen("POST", datetime(2027, 3, 28, 1, 30), {"aktion": "start", "art": "dst"}, kopf)
                self.assertEqual((s, self.db.stempel_lesen()), (403, None))

    def test_falsches_ende_ohne_echo_und_ohne_interna(self):
        # ungültiges Ende in der Umstellungsnacht: 400, die Uhr läuft weiter, keine Eingabe und keine Interna in der Antwort
        self.rufen("POST", datetime(2027, 3, 28, 1, 30), {"aktion": "start", "art": "dst"})
        for ende in ("<script>x</script>", "01:00", "99:99"):          # 01:00 liegt vor dem Beginn
            with self.subTest(ende=ende):
                s, b = self.rufen("POST", datetime(2027, 3, 28, 3, 30), {"aktion": "stop", "ende": ende})
                self.assertEqual(s, 400, b)
                self.assertNotIn("<script>", b)
                self.assertNotRegex(b, r"Traceback|tzinfo|utcoffset|datetime\(")
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_falsche_art_abgelehnt(self):
        s, _ = self.rufen("POST", datetime(2027, 3, 28, 1, 30), {"aktion": "start", "art": "x" * 300})
        self.assertEqual((s, self.db.stempel_lesen()), (400, None))


if __name__ == "__main__":
    unittest.main()
